"""Read-only AWS views. Credentials come from the SDK provider chain."""
import os
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from decimal import Decimal
from statistics import mean

TAG = {"Name":"tag:CloudRescueDemo","Values":["true"]}
METRICS = {
    "cpu":("AWS/EC2","CPUUtilization","InstanceId","Average"),
    "network_in":("AWS/EC2","NetworkIn","InstanceId","Sum"),
    "network_out":("AWS/EC2","NetworkOut","InstanceId","Sum"),
    "system_status":("AWS/EC2","StatusCheckFailed_System","InstanceId","Maximum"),
    "memory":("CWAgent","mem_used_percent","InstanceId","Average"),
    "ecs_cpu":("AWS/ECS","CPUUtilization","ClusterName","Average"),
    "lambda_errors":("AWS/Lambda","Errors","FunctionName","Sum"),
    "lambda_duration":("AWS/Lambda","Duration","FunctionName","Average"),
    "alb_latency":("AWS/ApplicationELB","TargetResponseTime","LoadBalancer","Average"),
    "alb_errors":("AWS/ApplicationELB","HTTPCode_Target_5XX_Count","LoadBalancer","Sum"),
}


class Observer:
    def __init__(self, session):
        self.session = session

    def metric(self, name, resource, hours=6, service=None):
        namespace, metric, dim, statistic = METRICS[name]
        dimensions = [{"Name":dim,"Value":resource}]
        if name == "ecs_cpu" and service:
            dimensions.append({"Name":"ServiceName","Value":service})
        end = datetime.now(timezone.utc)
        data = self.session.client("cloudwatch").get_metric_statistics(
            Namespace=namespace, MetricName=metric, Dimensions=dimensions,
            StartTime=end-timedelta(hours=hours), EndTime=end, Period=300,
            Statistics=[statistic])
        return {"metric":metric,"resource":resource,"period_seconds":300,
                "points":sorted(data["Datapoints"],key=lambda d:d["Timestamp"])}

    def error_rate(self, resource, hours):
        end=datetime.now(timezone.utc)
        args={"Namespace":"AWS/ApplicationELB","Dimensions":[{"Name":"LoadBalancer","Value":resource}],
              "StartTime":end-timedelta(hours=hours),"EndTime":end,"Period":300,"Statistics":["Sum"]}
        client=self.session.client("cloudwatch")
        def samples(name):
            return {p["Timestamp"]:p["Sum"] for p in client.get_metric_statistics(MetricName=name,**args)["Datapoints"]}
        traffic,failures=samples("RequestCount"),samples("HTTPCode_Target_5XX_Count")
        return {"metric":"Target 5xx percentage","resource":resource,"period_seconds":300,
                "points":[{"Timestamp":t,"Average":round(100*failures.get(t,0)/n,3),"Unit":"Percent"} for t,n in sorted(traffic.items()) if n>0]}

    def inventory(self):
        ec2 = self.session.client("ec2")
        instances = [i for page in ec2.get_paginator("describe_instances").paginate(Filters=[TAG])
                     for r in page["Reservations"] for i in r["Instances"]]
        statuses={}
        for offset in range(0,len(instances),100):
            ids=[i["InstanceId"] for i in instances[offset:offset+100]]
            for item in ec2.describe_instance_status(InstanceIds=ids,IncludeAllInstances=True)["InstanceStatuses"]:
                statuses[item["InstanceId"]]={"system_check":item.get("SystemStatus",{}).get("Status"),"instance_check":item.get("InstanceStatus",{}).get("Status")}
        return [{**statuses.get(i["InstanceId"],{}),"id":i["InstanceId"],"type":i["InstanceType"],"state":i["State"]["Name"],
                 "az":i["Placement"]["AvailabilityZone"]} for i in instances]

    def ecs(self):
        arn=os.environ.get("DEMO_SERVICE")
        cluster=os.environ.get("DEMO_CLUSTER")
        if not (arn and cluster):
            return {"available":False,"reason":"Demo ECS service is not configured"}
        response=self.session.client("ecs").describe_services(cluster=cluster,services=[arn])
        return {"services":[{k:s.get(k) for k in ("serviceName","status","desiredCount","runningCount","pendingCount","deployments")}
                            for s in response["services"]],"failures":response.get("failures",[])}

    def security(self):
        ec2=self.session.client("ec2")
        findings=[]
        for page in ec2.get_paginator("describe_volumes").paginate(Filters=[TAG]):
            for v in page["Volumes"]:
                if not v["Encrypted"]:
                    findings.append({"rule":"unencrypted-volume","resource":v["VolumeId"]})
                if v["State"]=="available":
                    findings.append({"rule":"unattached-volume","resource":v["VolumeId"],"gib":v["Size"],"volume_type":v["VolumeType"]})
        for page in ec2.get_paginator("describe_security_groups").paginate(Filters=[TAG]):
            for sg in page["SecurityGroups"]:
                for rule in sg["IpPermissions"]:
                    public=any(x["CidrIp"]=="0.0.0.0/0" for x in rule.get("IpRanges",[]))
                    public|=any(x["CidrIpv6"]=="::/0" for x in rule.get("Ipv6Ranges",[]))
                    if public and (rule["IpProtocol"]=="-1" or any(rule.get("FromPort",65536)<=p<=rule.get("ToPort",-1) for p in (22,3389))):
                        findings.append({"rule":"public-admin-ingress","resource":sg["GroupId"]})
        bucket=os.environ.get("BACKUP_BUCKET")
        if bucket:
            from botocore.exceptions import ClientError
            s3=self.session.client("s3")
            try:
                if s3.get_bucket_policy_status(Bucket=bucket)["PolicyStatus"]["IsPublic"]:
                    findings.append({"rule":"public-bucket-policy","resource":bucket})
            except ClientError as exc:
                if exc.response["Error"]["Code"]!="NoSuchBucketPolicy":
                    raise
        return {"scope":"tagged EC2 resources and the configured backup bucket policy","findings":findings}

    def cost(self):
        end=datetime.now(timezone.utc).date()
        start=end-timedelta(days=30)
        client=self.session.client("ce",region_name="us-east-1")
        pages=[]
        args=dict(TimePeriod={"Start":str(start),"End":str(end)},Granularity="DAILY",
                  Metrics=["UnblendedCost"],GroupBy=[{"Type":"DIMENSION","Key":"SERVICE"}])
        while True:
            page=client.get_cost_and_usage(**args)
            pages.extend(page["ResultsByTime"])
            if not page.get("NextPageToken"):
                break
            args["NextPageToken"]=page["NextPageToken"]
        months=defaultdict(lambda:defaultdict(Decimal))
        for row in pages:
            for group in row.get("Groups",[]):
                money=group["Metrics"]["UnblendedCost"]
                months[row["TimePeriod"]["Start"][:7]][money["Unit"]]+=Decimal(money["Amount"])
        return {"month_subtotals_in_selected_window":dict(months),"scope":"whole billing account, subject to IAM","through_exclusive":str(end),
                "notice":"Billing data can lag and estimated entries can change.","days":pages}

    def alarms(self):
        return [a for page in self.session.client("cloudwatch").get_paginator("describe_alarms").paginate(
            AlarmNamePrefix="cloudrescue-") for a in page["MetricAlarms"]]

    def logs(self):
        group=os.environ.get("CLOUDRESCUE_LOG_GROUP")
        if not group:
            return {"available":False,"reason":"Log group unconfigured"}
        return self.session.client("logs").filter_log_events(logGroupName=group,limit=100,
            startTime=int((datetime.now(timezone.utc)-timedelta(hours=1)).timestamp()*1000))["events"]

    def budgets(self):
        account=self.session.client("sts").get_caller_identity()["Account"]
        api=self.session.client("budgets",region_name="us-east-1")
        rows=[]
        for page in api.get_paginator("describe_budgets").paginate(AccountId=account):
            for b in page["Budgets"]:
                limit=b.get("BudgetLimit",{})
                actual=b.get("CalculatedSpend",{}).get("ActualSpend",{})
                pct=None
                if limit.get("Unit")==actual.get("Unit") and float(limit.get("Amount",0))>0:
                    pct=round(100*float(actual["Amount"])/float(limit["Amount"]),2)
                rows.append({"name":b["BudgetName"],"limit":limit,"observed":actual,"percent":pct})
        return rows

    def incidents(self):
        table=os.getenv("INCIDENT_TABLE")
        if not table:
            return {"available":False,"reason":"Demo incident table unconfigured"}
        return self.session.resource("dynamodb").Table(table).scan(Limit=100)["Items"]

    def notifications(self):
        events=self.incidents()
        if not isinstance(events,list):
            return events
        return [{"incident_id":e["id"],"status":e.get("notification"),"signal":e.get("signal")} for e in events]

    def load_balancer(self):
        arn=os.getenv("DEMO_TARGET_GROUP")
        if not arn:
            return {"available":False,"reason":"Demo target group unconfigured"}
        return self.session.client("elbv2").describe_target_health(TargetGroupArn=arn)["TargetHealthDescriptions"]

    def recommendations(self):
        end=datetime.now(timezone.utc)
        items=[]
        for i in self.inventory()[:20]:
            if i["state"]!="running":
                continue
            points=self.session.client("cloudwatch").get_metric_statistics(
                Namespace="AWS/EC2",MetricName="CPUUtilization",Dimensions=[{"Name":"InstanceId","Value":i["id"]}],
                StartTime=end-timedelta(days=7),EndTime=end,Period=3600,Statistics=["Average","Maximum"])["Datapoints"]
            if len(points)>=144 and mean(p["Average"] for p in points)<5 and max(p["Maximum"] for p in points)<25:
                items.append({"resource":i["id"],"action":"Review memory and peaks before rightsizing",
                              "coverage_hours":len(points),"mean_cpu":round(mean(p["Average"] for p in points),2)})
        rate=os.getenv("GP3_USD_PER_GIB_MONTH")
        for item in self.security()["findings"]:
            if item["rule"]=="unattached-volume":
                items.append({"resource":item["resource"],"action":"Review unattached volume ownership and retention",
                              "potential_monthly_storage_savings_usd":round(item["gib"]*float(rate),2) if rate is not None and item["volume_type"]=="gp3" else None,
                              "assumption":"Uses operator-supplied regional gp3 rate when supplied. Excludes IOPS and throughput."})
        return {"coverage":"up to 20 tagged instances","recommendations":items}
