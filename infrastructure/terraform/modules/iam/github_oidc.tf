# -----------------------------------------------------------------------------
# Optional GitHub Actions deployment identity.
#
# This role is intentionally broad: it provisions the entire environment,
# including IAM, Lake Formation, CloudTrail, and Budgets resources that the
# workload roles must not be able to change. It is a deployment identity, not
# an application runtime role. See README.md for the trust conditions and the
# operational guardrails expected around it.
# -----------------------------------------------------------------------------

resource "aws_iam_openid_connect_provider" "github" {
  count = var.create_github_oidc_role ? 1 : 0

  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
  thumbprint_list = [
    "6938fd4d98bab03faadb97b34396831e3780aea1",
    "1c58a3a8518e8759bf075b76b750d4f2df264fcd",
  ]

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-github-oidc"
  })
}

data "aws_iam_policy_document" "github_deploy_assume_role" {
  count = var.create_github_oidc_role ? 1 : 0

  statement {
    sid     = "AllowGitHubActionsOidc"
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github[0].arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringLike"
      variable = "token.actions.githubusercontent.com:sub"
      values = [
        "repo:${var.github_repo}:ref:refs/heads/main",
        "repo:${var.github_repo}:environment:${var.environment}",
      ]
    }
  }
}

resource "aws_iam_role" "github_deploy" {
  count = var.create_github_oidc_role ? 1 : 0

  name                 = "${local.name_prefix}-github-deploy"
  description          = "Broad GitHub Actions OIDC deployment role for the ${var.environment} environment. Deployment identity only."
  assume_role_policy   = data.aws_iam_policy_document.github_deploy_assume_role[0].json
  max_session_duration = 3600

  tags = merge(local.common_tags, {
    Name    = "${local.name_prefix}-github-deploy"
    Purpose = "github-actions-deployment"
  })

  lifecycle {
    precondition {
      condition     = var.github_repo != ""
      error_message = "github_repo must be set to owner/name when create_github_oidc_role is true."
    }
  }
}

resource "aws_iam_role_policy_attachment" "github_deploy" {
  for_each = {
    for policy_name, policy_arn in local.github_managed_policy_arns : policy_name => policy_arn
    if var.create_github_oidc_role
  }

  role       = one(aws_iam_role.github_deploy[*].name)
  policy_arn = each.value
}

data "aws_iam_policy_document" "github_deploy" {
  count = var.create_github_oidc_role ? 1 : 0

  statement {
    sid       = "PassProjectRolesToAwsServices"
    effect    = "Allow"
    actions   = ["iam:PassRole"]
    resources = ["arn:${local.partition}:iam::${var.account_id}:role/${local.name_prefix}-*"]
  }

  statement {
    sid    = "CloudTrailAdministration"
    effect = "Allow"
    actions = [
      "cloudtrail:CreateTrail",
      "cloudtrail:DeleteTrail",
      "cloudtrail:DescribeTrails",
      "cloudtrail:GetEventSelectors",
      "cloudtrail:GetTrailStatus",
      "cloudtrail:LookupEvents",
      "cloudtrail:PutEventSelectors",
      "cloudtrail:StartLogging",
      "cloudtrail:StopLogging",
      "cloudtrail:UpdateTrail",
    ]
    resources = ["*"]
  }

  statement {
    sid    = "BudgetsAdministration"
    effect = "Allow"
    actions = [
      "budgets:CreateBudget",
      "budgets:DeleteBudget",
      "budgets:DescribeBudget",
      "budgets:DescribeBudgets",
      "budgets:ModifyBudget",
      "budgets:UpdateBudget",
      "budgets:ViewBudget",
    ]
    resources = ["arn:${local.partition}:budgets::${var.account_id}:budget/*"]
  }
}

resource "aws_iam_role_policy" "github_deploy" {
  count = var.create_github_oidc_role ? 1 : 0

  name   = "${local.name_prefix}-github-deploy-inline"
  role   = one(aws_iam_role.github_deploy[*].id)
  policy = data.aws_iam_policy_document.github_deploy[0].json
}
