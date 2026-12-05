mock_provider "aws" {}
mock_provider "archive" {}

run "free_release_has_no_aws_modules" {
  command = plan
  variables {
    profile = "off"
  }
  assert {
    condition = length(module.control) == 0 && length(module.workload) == 0
    error_message = "The free release must create no AWS control plane or workload."
  }
}
