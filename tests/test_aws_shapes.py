"""Validate the SDK contract with Stubber, including sparse CloudWatch data."""
import os
import unittest
from datetime import datetime,timezone
from unittest.mock import Mock,patch
import boto3
from botocore.stub import ANY,Stubber
from fastapi import HTTPException
from service.aws_observer import Observer
from service.backup import BackupRequest,backup

class AWSContracts(unittest.TestCase):
    def client(self,name):
        return boto3.client(name,region_name="us-east-1",aws_access_key_id="unit-test",aws_secret_access_key="unit-test")
    def test_sparse_metric(self):
        client=self.client("cloudwatch");session=Mock();session.client.return_value=client
        with Stubber(client) as stub:
            stub.add_response("get_metric_statistics",{"Label":"CPUUtilization","Datapoints":[]},{
                "Namespace":"AWS/EC2","MetricName":"CPUUtilization","Dimensions":[{"Name":"InstanceId","Value":"i-demo"}],
                "StartTime":ANY,"EndTime":ANY,"Period":300,"Statistics":["Average"]})
            self.assertEqual(Observer(session).metric("cpu","i-demo")["points"],[])
    @patch.dict(os.environ,{"BACKUP_VAULT":"lab","BACKUP_ROLE":"demo"})
    def test_backup_rejects_untagged_target(self):
        client=self.client("ec2");session=Mock();session.client.return_value=client
        with Stubber(client) as stub:
            stub.add_response("describe_volumes",{"Volumes":[]},{"VolumeIds":["vol-01234567"],"Filters":[{"Name":"tag:CloudRescueDemo","Values":["true"]}]})
            with self.assertRaises(HTTPException) as caught:
                backup(session,BackupRequest(volume="vol-01234567",request_id="request-1"))
            self.assertEqual(caught.exception.status_code,403)
