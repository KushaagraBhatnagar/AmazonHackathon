#!/usr/bin/env bash
# Build and deploy Kohra Desk, then publish the frontend and the model files.
#
# Needs: AWS credentials in the environment, aws CLI v2, sam CLI, python3, make.
# Optional environment variables:
#   STACK_NAME (kohra-desk)   AWS_REGION (ap-south-1)   STAGE (prod)   ALERT_EMAIL
#   DEMO_OFFICER_USER / DEMO_OFFICER_PASSWORD   create or reset an officer login
#   DEMO_PATROL_USER  / DEMO_PATROL_PASSWORD    create or reset a patrol login
#   SEED_DEMO=1                                 load replay nights and the backtest scorecard into DynamoDB
#   KICKOFF_RUN=0                               skip the forecast run started right after deploying (default 1)
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$APP_DIR"

STACK_NAME="${STACK_NAME:-kohra-desk}"
REGION="${AWS_REGION:-ap-south-1}"
STAGE="${STAGE:-prod}"
export AWS_REGION="$REGION" AWS_DEFAULT_REGION="$REGION" SAM_CLI_TELEMETRY=0

echo "==> Building"
sam build

PARAMS=("Stage=$STAGE")
if [[ -n "${ALERT_EMAIL:-}" ]]; then
  PARAMS+=("AlertEmail=$ALERT_EMAIL")
fi

echo "==> Deploying stack $STACK_NAME to $REGION"
sam deploy \
  --stack-name "$STACK_NAME" \
  --region "$REGION" \
  --capabilities CAPABILITY_IAM CAPABILITY_NAMED_IAM \
  --resolve-s3 \
  --s3-prefix "$STACK_NAME" \
  --no-confirm-changeset \
  --no-fail-on-empty-changeset \
  --parameter-overrides "${PARAMS[@]}"

output() {
  aws cloudformation describe-stacks --stack-name "$STACK_NAME" --region "$REGION" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text
}

API_URL="$(output ApiUrl)"
CLIENT_ID="$(output UserPoolClientId)"
POOL_ID="$(output UserPoolId)"
WEB_BUCKET="$(output FrontendBucket)"
DATA_BUCKET="$(output DataBucket)"
DISTRIBUTION="$(output CloudFrontDistributionId)"
SITE_URL="$(output CloudFrontUrl)"

echo "==> Uploading model files to s3://$DATA_BUCKET/models/"
for f in models/model_*.json; do
  [[ -e "$f" ]] || continue
  aws s3 cp "$f" "s3://$DATA_BUCKET/models/$(basename "$f")" --content-type application/json --only-show-errors
done

echo "==> Writing frontend/config.js"
cat > frontend/config.js <<JS
// Written by scripts/deploy.sh for stack $STACK_NAME; do not edit by hand.
window.KOHRA_CONFIG = {
  apiUrl: "$API_URL",
  region: "$REGION",
  userPoolClientId: "$CLIENT_ID",
  demo: false
};
JS

echo "==> Uploading frontend to s3://$WEB_BUCKET"
aws s3 sync frontend "s3://$WEB_BUCKET" --delete --only-show-errors \
  --exclude "tests/*" --exclude "README.md" --exclude "*.md" \
  --cache-control "public, max-age=300"
# Pages and configuration must never be served stale.
for f in index.html patrol.html scorecard.html config.js; do
  [[ -e "frontend/$f" ]] || continue
  aws s3 cp "frontend/$f" "s3://$WEB_BUCKET/$f" --cache-control "no-cache" --only-show-errors
done

echo "==> Invalidating CloudFront cache"
aws cloudfront create-invalidation --distribution-id "$DISTRIBUTION" --paths "/*" \
  --query "Invalidation.Id" --output text

create_user() {  # username password group
  local user="$1" password="$2" group="$3"
  if ! aws cognito-idp admin-get-user --user-pool-id "$POOL_ID" --username "$user" >/dev/null 2>&1; then
    aws cognito-idp admin-create-user --user-pool-id "$POOL_ID" --username "$user" \
      --user-attributes Name=name,Value="$user" --message-action SUPPRESS >/dev/null
  fi
  aws cognito-idp admin-set-user-password --user-pool-id "$POOL_ID" --username "$user" \
    --password "$password" --permanent
  aws cognito-idp admin-add-user-to-group --user-pool-id "$POOL_ID" --username "$user" --group-name "$group"
  echo "    user $user in group $group"
}

if [[ -n "${DEMO_OFFICER_USER:-}" && -n "${DEMO_OFFICER_PASSWORD:-}" ]]; then
  echo "==> Creating officer login"
  create_user "$DEMO_OFFICER_USER" "$DEMO_OFFICER_PASSWORD" officers
fi
if [[ -n "${DEMO_PATROL_USER:-}" && -n "${DEMO_PATROL_PASSWORD:-}" ]]; then
  echo "==> Creating patrol login"
  create_user "$DEMO_PATROL_USER" "$DEMO_PATROL_PASSWORD" patrols
fi

if [[ "${SEED_DEMO:-0}" == "1" ]]; then
  echo "==> Seeding replay nights"
  TABLE_NAME="$(output TableName)" python3 scripts/seed_demo.py
fi

if [[ "${KICKOFF_RUN:-1}" == "1" ]]; then
  # Run the most recent forecast cycle now, so the live screen has a plan before the next scheduled run.
  HOUR_IST="$(TZ=Asia/Kolkata date +%H)"
  if (( 10#$HOUR_IST >= 12 && 10#$HOUR_IST < 22 )); then RUN=1800
  elif (( 10#$HOUR_IST >= 22 )); then RUN=2200
  else RUN=0000; fi
  echo "==> Starting the $RUN forecast run"
  FUNCTION="$(output RunForecastFunctionName)"
  if aws lambda invoke --function-name "$FUNCTION" --cli-binary-format raw-in-base64-out \
       --payload "{\"run\": \"$RUN\", \"retry\": false}" /tmp/kohra-kickoff.json >/dev/null; then
    head -c 600 /tmp/kohra-kickoff.json; echo
  else
    echo "    (the first run failed; the scheduled runs will try again - check the run-forecast logs)"
  fi
fi

echo
echo "Control room: $SITE_URL"
echo "Patrol form:  $SITE_URL/patrol.html"
echo "API:          $API_URL/api/health"
