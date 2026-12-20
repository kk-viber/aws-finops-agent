# finops: idle or oversized ec2 instance (1 resource)

Branch: `finops/02-ec2-idle`  
Labels: finops

**Estimated saving: $70.08/month** (list-price estimate, see the report for method)

Opened by aws-finops-agent from a read-only audit. Nothing has been changed in AWS: this PR only edits Terraform. Review the plan below, then merge to let your normal pipeline apply it.

| Resource | Terraform address | Evidence | Saving/mo | Confidence |
|---|---|---|---|---|
| api-server | `aws_instance.api_server` | m5.xlarge: CPU average 2.1% and max 7.8% over 14 days | $70.08 | medium |

### Why
- **api-server:** m5.xlarge: CPU average 2.1% and max 7.8% over 14 days. Downsize to m5.large. Check memory use first: CloudWatch has no memory metric without the agent.

### Rollback
Revert this PR and apply again. For a removed resource, restore from the snapshot or re-create it from the reverted code.

### Before merging
Run `terraform plan` on this branch and check that it only touches the resources listed above.

### Diff

```diff
--- a/demo-infra/compute.tf
+++ b/demo-infra/compute.tf
@@ -1,6 +1,6 @@
 resource "aws_instance" "api_server" {
   ami           = var.ami_id
-  instance_type = "m5.xlarge"
+  instance_type = "m5.large"
 
   tags = {
     Name          = "api-server"
```
