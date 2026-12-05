"""CloudWatch and ECS event bridge. DynamoDB reserves an event before any effects."""
import os
import time
import json
import boto3
from botocore.exceptions import ClientError

def handler(event,context):
    table=boto3.resource("dynamodb").Table(os.environ["LEDGER"])
    if event.get("source")=="cloudrescue.scheduler":
        return reconcile(os.environ,int(time.time()),table,boto3.client("ecs"),boto3.client("sns"))
    if event.get("source") not in {"aws.cloudwatch","aws.ecs"} or not event.get("id"):
        raise ValueError("Unsupported event")
    detail=event["detail"]
    if event["source"]=="aws.ecs":
        if detail.get("clusterArn")!=os.environ.get("CLUSTER") or detail.get("group")!="service:cloudrescue-demo":
            return {"status":"ignored"}
        name="ECS task stopped"
        state="ECS scheduler reconciles desired count"
    else:
        name=detail.get("alarmName","")
        if not name.startswith("cloudrescue-"):
            return {"status":"ignored"}
        state=detail.get("state",{}).get("value","UNKNOWN")
    key=event["id"]
    item={"id":key,"received":int(time.time()),"event_time":event["time"],"signal":name,"state":state,
          "expires":int(time.time())+86400*90,"notification":"pending"}
    try:
        table.put_item(Item=item,ConditionExpression="attribute_not_exists(id)")
    except ClientError as exc:
        if exc.response["Error"]["Code"]!="ConditionalCheckFailedException":
            raise
        item=table.get_item(Key={"id":key},ConsistentRead=True)["Item"]
        if item["notification"]=="sent":
            return {"status":"duplicate"}
    # SNS uses at-least-once delivery. The incident ID correlates duplicate notifications.
    boto3.client("sns").publish(TopicArn=os.environ["TOPIC"],Subject=("CloudRescue "+name)[:100],
        Message=json.dumps({"id":key,"signal":name,"state":state,"time":event["time"]}))
    table.update_item(Key={"id":key},UpdateExpression="SET #n=:s",ExpressionAttributeNames={"#n":"notification"},
                      ExpressionAttributeValues={":s":"sent"})
    return {"status":"recorded","id":key}

def reconcile(env, now, table, ecs, sns):
    """Sample service state and reconcile the explicitly approved minimum desired count."""
    cluster=env.get("CLUSTER")
    if not cluster:
        return {"status":"unconfigured"}
    response=ecs.describe_services(cluster=cluster,services=["cloudrescue-demo"],include=["TAGS"])
    services=response.get("services",[])
    if len(services)!=1 or response.get("failures"):
        raise ValueError("Configured demo service unavailable")
    service=services[0]
    tags={t["key"]:t["value"] for t in service.get("tags",[])}
    if tags.get("CloudRescueDemo")!="true" or tags.get("Project")!="CloudRescue" or service["clusterArn"]!=cluster:
        raise ValueError("Demo scope check failed")
    key="reconcile#"+service["serviceArn"]
    previous=table.get_item(Key={"id":key},ConsistentRead=True).get("Item",{})
    desired,running=service["desiredCount"],service["runningCount"]
    healthy=desired>=2 and running>=desired
    if healthy and (not previous or previous.get("state")=="healthy"):
        return {"status":"healthy"}
    old_state=previous.get("state","healthy")
    start=int(previous.get("first_seen",now)) if old_state!="healthy" else now
    attempt=int(previous.get("attempts",0)) if old_state!="healthy" else 0
    last=int(previous.get("last_action",0)) if old_state!="healthy" else 0
    dry=env.get("REPAIR_ENABLED")!="true"
    reserves_repair=not healthy and desired<2 and not dry and attempt<2 and now-last>=600
    state="healthy" if healthy else "observing"
    if not healthy and now-start>=1800:
        state="escalated"
        reserves_repair=False
    version=int(previous.get("version",0))
    row={"id":key,"signal":"ECS desired count reconciliation","state":state,"version":version+1,
         "desired":desired,"running":running,"first_seen":start,"observed":now,"dry_run":dry,
         "attempts":attempt+int(reserves_repair),"last_action":now if reserves_repair else last,"expires":now+90*86400}
    if healthy:
        row["observed_recovery_seconds"]=now-start
    args={"Item":row,"ConditionExpression":"attribute_not_exists(id)"}
    if previous:
        args.update(ConditionExpression="#v=:v",ExpressionAttributeNames={"#v":"version"},ExpressionAttributeValues={":v":version})
    try:
        table.put_item(**args)
    except ClientError as exc:
        if exc.response["Error"]["Code"]=="ConditionalCheckFailedException":
            return {"status":"concurrent observation"}
        raise
    if reserves_repair:
        ecs.update_service(cluster=cluster,service=service["serviceArn"],desiredCount=2)
    if state!=old_state:
        # Each transition is a separate incident record; the controller row holds current state.
        event_id=key+"#"+str(version+1)
        table.put_item(Item={**row,"id":event_id,"event_time":str(now)})
        sns.publish(TopicArn=env["TOPIC"],Subject="CloudRescue ECS "+state,Message=json.dumps({"id":event_id,"state":state,"running":running,"desired":desired,"dry_run":dry}))
    return {"status":state,"action_reserved":reserves_repair,"dry_run":dry}
