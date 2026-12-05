"""Native AWS Backup jobs. Restores create a separate volume for manual inspection."""
import os
from fastapi import HTTPException
from pydantic import BaseModel,Field
from service.aws_observer import TAG

class BackupRequest(BaseModel):
    volume: str=Field(pattern=r"^vol-[a-f0-9]{8,17}$")
    request_id: str=Field(pattern=r"^[A-Za-z0-9_-]{8,50}$")
    dry_run: bool=True

class RestoreRequest(BaseModel):
    recovery_point: str=Field(min_length=15,max_length=300)
    az: str=Field(pattern=r"^[a-z0-9-]+[a-z]$")
    request_id: str=Field(pattern=r"^[A-Za-z0-9_-]{8,50}$")
    confirm_new_volume: bool=False
    dry_run: bool=True

def scope():
    vault,role=os.environ.get("BACKUP_VAULT"),os.environ.get("BACKUP_ROLE")
    if not (vault and role):
        raise HTTPException(503,"Configure the CloudRescue backup vault and service role")
    return vault,role

def backup(session,request):
    vault,role=scope()
    matches=session.client("ec2").describe_volumes(VolumeIds=[request.volume],Filters=[TAG])["Volumes"]
    if len(matches)!=1 or not matches[0]["Encrypted"]:
        raise HTTPException(403,"Only encrypted, tagged demonstration volumes are eligible")
    account=session.client("sts").get_caller_identity()["Account"]
    arn=f"arn:aws:ec2:{session.region_name}:{account}:volume/{request.volume}"
    if request.dry_run:
        return {"status":"planned","target":arn,"vault":vault}
    return session.client("backup").start_backup_job(BackupVaultName=vault,ResourceArn=arn,IamRoleArn=role,
        IdempotencyToken=request.request_id,Lifecycle={"DeleteAfterDays":int(os.getenv("BACKUP_RETENTION_DAYS","7"))},
        RecoveryPointTags={"CloudRescueDemo":"true"})

def restore(session,request):
    vault,role=scope()
    api=session.client("backup")
    point=api.describe_recovery_point(BackupVaultName=vault,RecoveryPointArn=request.recovery_point)
    if point.get("ResourceType")!="EBS" or point.get("Status")!="COMPLETED":
        raise HTTPException(409,"Choose a completed EBS recovery point from the demo vault")
    if api.list_tags(ResourceArn=request.recovery_point).get("Tags",{}).get("CloudRescueDemo")!="true":
        raise HTTPException(403,"Recovery point lacks CloudRescueDemo tag")
    zones=session.client("ec2").describe_availability_zones(ZoneNames=[request.az])["AvailabilityZones"]
    if not zones or zones[0]["State"]!="available":
        raise HTTPException(400,"Unavailable destination zone")
    metadata=api.get_recovery_point_restore_metadata(BackupVaultName=vault,RecoveryPointArn=request.recovery_point)["RestoreMetadata"]
    metadata.update(availabilityZone=request.az,encrypted="true",volumeType="gp3")
    if request.dry_run:
        return {"status":"planned","target":"new unattached encrypted EBS volume","az":request.az}
    if not request.confirm_new_volume:
        raise HTTPException(409,"Explicit approval required to create a billable volume")
    return api.start_restore_job(RecoveryPointArn=request.recovery_point,Metadata=metadata,IamRoleArn=role,
        ResourceType="EBS",IdempotencyToken=request.request_id)

def jobs(session):
    vault,_=scope()
    api=session.client("backup")
    points=api.list_recovery_points_by_backup_vault(BackupVaultName=vault,MaxResults=100)["RecoveryPoints"]
    known={p["RecoveryPointArn"] for p in points}
    restores=[r for r in api.list_restore_jobs(ByResourceType="EBS",MaxResults=100)["RestoreJobs"] if r.get("RecoveryPointArn") in known]
    return {"restore_jobs":restores,"backup_jobs":api.list_backup_jobs(ByBackupVaultName=vault,MaxResults=100)["BackupJobs"],
            "recovery_points":points}
