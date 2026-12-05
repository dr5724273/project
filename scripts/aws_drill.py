"""Explicit manual resilience exercises against the Terraform-created resources only."""
import argparse
import json
import time
import uuid
import boto3
from pathlib import Path

def assert_demo(tags):
    labels={t.get("Key",t.get("key")):t.get("Value",t.get("value")) for t in tags}
    if labels.get("CloudRescueDemo")!="true" or labels.get("Project")!="CloudRescue":
        raise ValueError("Required CloudRescue project and demo tags are missing")

def drill(args):
    session=boto3.Session()
    account=session.client("sts").get_caller_identity()["Account"]
    if args.account!=account:
        raise ValueError("Selected AWS account differs from supplied account")
    result={"scenario":args.kind,"account":account,"region":session.region_name,"dry_run":not args.execute,
            "started_epoch":time.time(),"id":str(uuid.uuid4())}
    if args.kind=="ec2":
        client=session.client("ec2")
        rows=client.describe_instances(InstanceIds=[args.target])["Reservations"]
        instance=rows[0]["Instances"][0]
        assert_demo(instance.get("Tags",[]))
        if instance["State"]["Name"]!="running" or instance["RootDeviceType"]!="ebs":
            raise ValueError("Use the running EBS-backed lab instance")
        if args.execute:
            requested=False
            try:
                client.stop_instances(InstanceIds=[args.target]);requested=True
                client.get_waiter("instance_stopped").wait(InstanceIds=[args.target])
                result["detected_epoch"]=time.time()
            finally:
                if requested:
                    # An interrupted wait can leave the instance stopping. Complete the wait before restarting.
                    client.get_waiter("instance_stopped").wait(InstanceIds=[args.target])
                    client.start_instances(InstanceIds=[args.target])
            client.get_waiter("instance_status_ok").wait(InstanceIds=[args.target])
    else:
        client=session.client("ecs");cluster=args.cluster
        if not cluster:
            raise ValueError("Supply the demo ECS cluster")
        services=client.describe_services(cluster=cluster,services=[args.target],include=["TAGS"])["services"]
        if len(services)!=1 or services[0]["serviceName"]!="cloudrescue-demo":
            raise ValueError("Use the CloudRescue demo service")
        service=services[0];assert_demo(service.get("tags",[]))
        tasks=client.list_tasks(cluster=cluster,serviceName=service["serviceName"],desiredStatus="RUNNING")["taskArns"]
        if not tasks or service["runningCount"]<2:
            raise ValueError("At least two running demo tasks are required")
        if args.execute:
            client.stop_task(cluster=cluster,task=tasks[0],reason="CloudRescue approved isolated demonstration")
            client.get_waiter("tasks_stopped").wait(cluster=cluster,tasks=[tasks[0]])
            result["detected_epoch"]=time.time()
            client.get_waiter("services_stable").wait(cluster=cluster,services=[args.target])
            after=client.list_tasks(cluster=cluster,serviceName=service["serviceName"],desiredStatus="RUNNING")["taskArns"]
            if tasks[0] in after or not (set(after)-set(tasks)):
                raise RuntimeError("No healthy replacement task observed")
    result.update(status="verified" if args.execute else "planned",finished_epoch=time.time())
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind",choices=["ec2","ecs"])
    p.add_argument("--target",required=True)
    p.add_argument("--account",required=True)
    p.add_argument("--cluster")
    p.add_argument("--execute",action="store_true",help="Approve a real interruption of the tagged resource")
    print(json.dumps(drill(p.parse_args()),indent=2))
