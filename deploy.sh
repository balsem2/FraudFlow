#!/bin/bash
# deploy.sh - Run this to deploy to AWS App Runner

set -e

echo "🚀 Deploying to AWS App Runner..."

# 1. Login to ECR (if using ECR)
# aws ecr get-login-password --region eu-north-1 | docker login --username AWS --password-stdin 123456789.dkr.ecr.eu-north-1.amazonaws.com

# 2. Build and push (for ECS/Fargate)
# docker build -t fraudflow-dashboard .
# docker tag fraudflow-dashboard:latest 123456789.dkr.ecr.eu-north-1.amazonaws.com/fraudflow-dashboard:latest
# docker push 123456789.dkr.ecr.eu-north-1.amazonaws.com/fraudflow-dashboard:latest
# aws ecs update-service --cluster fraudflow --service fraudflow-dashboard --force-new-deployment --region eu-north-1

# 3. For App Runner with GitHub - just push to repo
git add .
git commit -m "Deploy: updated dashboard $(date '+%Y-%m-%d %H:%M')"
git push origin main

echo "✅ Pushed to GitHub. App Runner will auto-deploy in 2-3 minutes."
echo "🌐 Check your App Runner service URL"