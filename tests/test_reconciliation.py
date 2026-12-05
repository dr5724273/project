import unittest
from unittest.mock import Mock
from infra.handler import reconcile

class ECSReconciliation(unittest.TestCase):
    def setUp(self):
        self.ecs=Mock()
        self.service={"serviceArn":"arn:service/demo","clusterArn":"arn:cluster/demo","desiredCount":1,"runningCount":1,
                      "tags":[{"key":"CloudRescueDemo","value":"true"},{"key":"Project","value":"CloudRescue"}]}
        self.ecs.describe_services.return_value={"services":[self.service]}
        self.table=Mock();self.table.get_item.return_value={}
        self.sns=Mock();self.env={"CLUSTER":"arn:cluster/demo","TOPIC":"demo","REPAIR_ENABLED":"false"}

    def invoke(self,now=10000):
        return reconcile(self.env,now,self.table,self.ecs,self.sns)

    def test_default_observes_without_write_to_service(self):
        self.assertEqual(self.invoke()["status"],"observing")
        self.ecs.update_service.assert_not_called()

    def test_repair_reserves_before_action_and_cools_down(self):
        self.env["REPAIR_ENABLED"]="true"
        self.assertTrue(self.invoke()["action_reserved"])
        self.ecs.update_service.assert_called_once_with(cluster=self.env["CLUSTER"],service=self.service["serviceArn"],desiredCount=2)
        state=self.table.put_item.call_args_list[0].kwargs["Item"]
        self.table.get_item.return_value={"Item":state}
        self.assertFalse(self.invoke(10100)["action_reserved"])
        self.assertEqual(self.ecs.update_service.call_count,1)

    def test_recovers_and_escalates_based_on_observations(self):
        self.table.get_item.return_value={"Item":{"state":"observing","version":3,"first_seen":7000}}
        self.assertEqual(self.invoke()["status"],"escalated")
        self.service.update(desiredCount=2,runningCount=2)
        self.assertEqual(self.invoke()["status"],"healthy")
        row=self.table.put_item.call_args_list[-2].kwargs["Item"]
        self.assertEqual(row["observed_recovery_seconds"],3000)

    def test_tag_mismatch_blocks_writes(self):
        self.service["tags"]=[]
        with self.assertRaises(ValueError):
            self.invoke()
        self.table.put_item.assert_not_called()
