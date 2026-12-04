"""CloudWatch and ECS event bridge. DynamoDB reserves an event before any effects."""
import os
import time
import json
import boto3
from botocore.exceptions import ClientError

def handler(event,context):
    table=boto3.resource("dynamodb").Table(os.environ["LEDGER"])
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
