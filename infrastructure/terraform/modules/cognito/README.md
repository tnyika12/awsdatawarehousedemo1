# Cognito module

Creates the Amazon Cognito user pool, hosted UI domain, public SPA app client, and authorization groups used by the Nexus dashboard and FastAPI backend.

- Email address is the username and the only account-recovery channel.
- Passwords require at least 12 characters with upper case, lower case, a number, and a symbol.
- TOTP software-token MFA is available and enforced according to `mfa_configuration`.
- Advanced security is enabled in `AUDIT` mode, which records threat-protection risk events without automatically blocking sign-ins.
- The SPA client is a public OAuth 2.0 client (no secret) using the authorization code flow with `openid`, `email`, and `profile` scopes.
- Groups `admins`, `engineers`, and `analysts` carry precedence 1, 2, and 3.

## Resources created

| Resource | Name | Notes |
| --- | --- | --- |
| `aws_cognito_user_pool.this` | `<prefix>-users` | Plus tier, AUDIT advanced security, deletion protection configurable. |
| `aws_cognito_user_pool_domain.this` | `<domain_prefix>-<account_id>` | Cognito prefix domain (no ACM certificate). |
| `aws_cognito_user_pool_client.spa` | `<prefix>-spa` | No secret, authorization code flow. |
| `aws_cognito_user_group.this` | `admins`, `engineers`, `analysts` | Precedence 1, 2, 3. |

## Usage

```hcl
module "cognito" {
  source = "../../modules/cognito"

  project     = "nexus"
  environment = "dev"

  domain_prefix        = "nexus-dev"
  deletion_protection  = false
  mfa_configuration    = "OPTIONAL"

  callback_urls = ["http://localhost:5173/callback", "https://app.dev.nexus.example/callback"]
  logout_urls   = ["http://localhost:5173/", "https://app.dev.nexus.example/"]

  tags = local.tags
}
```

## Inputs

| Name | Type | Default | Description |
| --- | --- | --- | --- |
| `project` | `string` | required | First segment of resource names. |
| `environment` | `string` | required | Second segment of resource names. |
| `callback_urls` | `list(string)` | required | Allowed OAuth callback URLs. |
| `logout_urls` | `list(string)` | required | Allowed post-logout redirect URLs. |
| `domain_prefix` | `string` | required | Hosted-UI prefix; the final domain is `<domain_prefix>-<account_id>`. |
| `deletion_protection` | `bool` | `true` | Enable Cognito deletion protection. |
| `mfa_configuration` | `string` | `"OPTIONAL"` | `OFF`, `OPTIONAL`, or `ON`; `OPTIONAL`/`ON` enable TOTP. |
| `tags` | `map(string)` | `{}` | Additional tags; overrides the default `Owner` and `CostCenter`. |

## Outputs

| Name | Description |
| --- | --- |
| `user_pool_id` | User pool ID. |
| `user_pool_arn` | User pool ARN. |
| `client_id` | Public SPA client ID. |
| `issuer` | OIDC issuer URL. |
| `jwks_uri` | JWKS URL for token validation. |
| `domain` | Full hosted-UI domain (host name only). |
| `group_names` | Sorted group names. |

## Hosted UI URL pattern

The Cognito prefix domain is `<domain_prefix>-<account_id>.auth.<region>.amazoncognito.com`. Use the `domain` output as the host:

```text
https://<domain>/login?client_id=<client_id>&response_type=code&scope=openid+email+profile&redirect_uri=<url-encoded-callback>
```

For example:

```text
https://nexus-dev-123456789012.auth.us-east-1.amazoncognito.com/login?client_id=1a2b3c4d5e6f7g8h9i0j&response_type=code&scope=openid+email+profile&redirect_uri=https%3A%2F%2Fapp.dev.nexus.example%2Fcallback
```

The logout endpoint is:

```text
https://<domain>/logout?client_id=<client_id>&logout_uri=<url-encoded-logout-url>
```

The frontend exchanges the authorization code at `https://<domain>/oauth2/token` and must send the exact registered `redirect_uri`. The API validates access tokens against the issuer and JWKS URL:

```text
https://cognito-idp.<region>.amazonaws.com/<user_pool_id>/.well-known/openid-configuration
https://cognito-idp.<region>.amazonaws.com/<user_pool_id>/.well-known/jwks.json
```

## Prerequisites

1. **Callback URL registration.** Cognito requires an exact match, including scheme, host, path, and trailing slash. Local development URLs such as `http://localhost:5173/callback` are allowed; production callbacks must use HTTPS.
2. **Domain uniqueness.** The prefix domain must be unique in the AWS region. The `<prefix>-<account_id>` convention makes collisions unlikely but does not guarantee uniqueness across all accounts.
3. **Email delivery.** The pool uses Cognito's default email sender (`COGNITO_DEFAULT`), which is rate-limited (approximately 50 messages per day) and not suitable for production volumes. To use Amazon SES, add an `email_configuration` block with `email_sending_account = "DEVELOPER"`, a verified `source_arn`, and the SES identity.
4. **Advanced security tier.** Advanced security features are part of the **Plus** feature tier. The module sets `user_pool_tier = "PLUS"`; lowering it to `LITE` or `ESSENTIALS` will make the AUDIT configuration invalid.
5. **MFA.** `OPTIONAL` and `ON` require an authenticator application for TOTP. SMS MFA is intentionally not configured because it requires an SMS role and per-message charges.
6. **Deletion protection.** With `deletion_protection = true`, `terraform destroy` fails until the setting is changed to `false` and applied.

## Cost notes

- Cognito charges per monthly active user (MAU). The **Plus** tier is the highest of the three feature tiers and is required here for advanced security; review the current [Cognito pricing](https://aws.amazon.com/cognito/pricing/) before enabling it in a large user base.
- Hosted UI and OIDC endpoints have no separate charge.
- Default Cognito email has no per-message charge but is rate-limited. SES email is billed per message and requires a verified domain or address.
- Advanced security AUDIT mode records risk events; it does not add per-event charges beyond the Plus tier MAU price.
