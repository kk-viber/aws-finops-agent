# Lets the weekly GitHub Actions run assume a read-only role with no stored AWS keys.
# Apply this once, by hand, in the account you want to audit.

variable "github_repo" {
  type        = string
  description = "owner/name of the repository allowed to assume the role"
}

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringLike"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:${var.github_repo}:ref:refs/heads/main"]
    }
  }
}

resource "aws_iam_role" "finops_audit" {
  name               = "finops-agent-readonly"
  assume_role_policy = data.aws_iam_policy_document.trust.json
}

resource "aws_iam_role_policy" "read_only" {
  name   = "finops-agent-readonly"
  role   = aws_iam_role.finops_audit.id
  policy = file("${path.module}/readonly-policy.json")
}

output "role_arn" {
  value = aws_iam_role.finops_audit.arn
}
