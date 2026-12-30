# Student Registration System · CI/CD on AWS

**Ankush Goel** · [Assignment repository](https://github.com/ankush0509/flask_Practice) · [GitHub Actions workflow](.github/workflows/ci-cd.yml)

I deployed the [Flask starter project](https://github.com/mohanDevOps-arch/flask_Practice) on Amazon EC2 in Sydney. The app stores student records in MongoDB. I added a database health check, expanded the tests and automated deployment on every push to `main`.

## Deployment results

| Flask CI/CD run | Commit | Result | Screenshots |
|---|---|---|---|
| [#1 Initial deployment](https://github.com/ankush0509/flask_Practice/actions/runs/52758785685) | `db0b61c` | All 7 tests passed. EC2 started the Flask container and both health checks passed. | [Run summary](Screenshots/33_Successful_Pipeline.png) · [Stages](Screenshots/34_Pipeline_All_Stages.png) · [Success email](Screenshots/35_Success_Email.png) |
| [#2 Intentional failure](https://github.com/ankush0509/flask_Practice/actions/runs/52774194855) | `c6fc5de` | I added a failing assertion. Pytest reported 1 failure and 7 passes. GitHub skipped the build, ECR push and deployment. The email identified the Test stage. | [Failed test](Screenshots/38_Intentional_Pipeline_Failure.png) · [Failure email](Screenshots/39_Failure%20Email.png) |
| [#3 Redeployment](https://github.com/ankush0509/flask_Practice/actions/runs/52774917489) | `a534a6d` | I removed the failing test. All 7 tests passed and EC2 replaced the Flask container. The student record was still present. | [Redeployment](Screenshots/40_Successful_Redeployment.png) · [Success email](Screenshots/40_redeployment_email.png) · [Saved record](Screenshots/41_Data_Persistence_After_Redeployment.png) |

[Run #4](https://github.com/ankush0509/flask_Practice/actions/runs/52777023136) also passed all seven tests and both health checks after the documentation push.

The deployment logs show the Flask container ID changed from `ace441e18868` to `4ed9a9766e5c`. MongoDB kept its data in the `flask-mongodb-data` volume.

**Application evidence** · [Live application](Screenshots/36_AWS_Live_Application.png) · [Health check](Screenshots/37_AWS_Health_Check.png)

## How the pipeline works

1. GitHub Actions checks out the commit, sets up Python 3.12 and installs [requirements.txt](requirements.txt).
2. [Pytest](test_app.py) uses a temporary MongoDB 7 service. The tests cover listing, adding, updating and deleting students, a missing email field, and both health responses.
3. After the tests pass, Docker builds the [image](Dockerfile) and tags it with the full Git commit SHA. GitHub OIDC supplies temporary AWS credentials to push the image to ECR.
4. The runner opens an EC2 Instance Connect Endpoint tunnel to the private IP on port 22. SSH verifies the server key and runs the deployment as `ec2-user`. I chose this approach so GitHub-hosted runners can connect without opening SSH to the internet.
5. EC2 uses its own IAM role to pull the image. The script starts or reuses MongoDB, prepares a database user with read/write access to `student_db`, then stops and removes the previous Flask container. Gunicorn serves the new image on port 5000. Both containers use `--restart unless-stopped`.
6. The script polls `/health` on EC2. After the first healthy response it waits five seconds and checks again. The route returns HTTP 200 when the MongoDB ping succeeds and 503 when it fails. A failed check prevents a success notification.
7. Gmail SMTP sends the result. Both messages include the branch, commit and run link. Success includes the target and image tag. Failure names the failed stage.

## AWS prerequisites

- **ECR and EC2** — Create a private `flask-practice` repository and an Amazon Linux 2023 x86-64 instance in `ap-southeast-2`. I used a `t3.small` with a public IPv4 address and an SSH key pair. Allow outbound access to ECR, Docker Hub and package repositories.
- **Networking** — Allow TCP 5000 and administrative SSH from your own IP. Create an EC2 Instance Connect Endpoint in the VPC with client IP preservation off. Allow outbound SSH from the endpoint and inbound TCP 22 on the instance from the endpoint security group. My setup uses the same group for both. MongoDB has no published host port.
- **EC2 role** — Attach an instance profile with `ecr:GetAuthorizationToken` and repository-scoped `ecr:BatchGetImage`, `ecr:GetDownloadUrlForLayer` and `ecr:BatchCheckLayerAvailability`.
- **GitHub role** — Configure the GitHub OIDC provider with audience `sts.amazonaws.com`. Restrict the trust policy to this repository's `main` branch using the repository's OIDC subject. Grant ECR token access and scope the image push permissions to this repository. Allow `ec2-instance-connect:OpenTunnel` only on the chosen endpoint, private IP and port 22, plus EC2 instance and endpoint describe permissions. See [GitHub OIDC](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws) and [ECR push permissions](https://docs.aws.amazon.com/AmazonECR/latest/userguide/image-push-iam.html).

Run once on a fresh EC2 host with AWS CLI, Python 3 and curl installed. The deployment account needs passwordless sudo.

```bash
sudo dnf install -y docker
sudo systemctl enable --now docker
sudo docker network create flask-network
sudo docker volume create flask-mongodb-data
sudo docker pull mongo:7.0
```

## GitHub Actions secrets

In **Settings → Secrets and variables → Actions**, add each name below as a separate repository secret. Enable Actions on the fork. Keep private keys and real environment files outside the repository.

| Secret | Value to supply |
|---|---|
| `AWS_REGION` | AWS region used by EC2 and ECR |
| `AWS_ROLE_ARN` | ARN of the GitHub OIDC role |
| `ECR_REPOSITORY` | Private repository name, without the registry or tag |
| `EC2_ENDPOINT_ID` | EC2 Instance Connect Endpoint ID |
| `EC2_PRIVATE_IP` | Instance private IPv4 address used by the tunnel |
| `EC2_HOST` | Public host or IP used in the link and for SSH host verification |
| `EC2_KNOWN_HOSTS` | Verified OpenSSH host entry matching `EC2_HOST` |
| `EC2_SSH_KEY` | Complete multiline private key for the EC2 user |
| `MONGO_ROOT_PASSWORD` | Strong random password used to initialize MongoDB. Keep it consistent with the existing volume. |
| `SECRET_KEY` | Independent random Flask secret |
| `SMTP_USERNAME` | Sending Gmail address |
| `SMTP_PASSWORD` | Google app password for that account |
| `EMAIL_TO` | Recipient address for both outcomes |

The deployment builds `MONGO_URI` at runtime for the application user. [The environment template](.env.example) contains placeholders. If the public IP changes, update both the host and the verified host entry.

## Manual deployment if GitHub Actions is unavailable

For an existing installation, select a previously tested image in ECR and copy its full 40-character commit tag. Avoid deploying while another deployment is running. Connect from the allowed administrator IP with `ssh -i /path/to/key.pem ec2-user@<EC2_HOST>`. Verify the host key against the EC2 console.

Run this block in Bash on EC2. It uses the instance role, reuses the installed app's two environment settings without printing them, and leaves MongoDB and its volume in place. It keeps the previous container stopped for rollback until the new one passes both checks. Expect a short interruption.

```bash
(
  set -euo pipefail
  read -rp "ECR commit tag: " tag
  [[ $tag =~ ^[a-f0-9]{40}$ ]] || exit 1
  region=ap-southeast-2
  account=$(aws sts get-caller-identity --query Account --output text --region "$region")
  registry="$account.dkr.ecr.$region.amazonaws.com"
  image="$registry/flask-practice:$tag"
  sudo docker network inspect flask-network >/dev/null
  sudo docker inspect -f '{{.State.Running}}' mongodb | grep -qx true
  if sudo docker container inspect flask-previous >/dev/null 2>&1; then
    echo "Resolve the previous rollback container first."
    exit 1
  fi
  umask 077
  work=$(mktemp -d)
  trap 'sudo rm -rf -- "$work"' EXIT
  sudo docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' flask-app |
    grep -E '^(MONGO_URI|SECRET_KEY)=' > "$work/app.env"
  grep -q '^MONGO_URI=.' "$work/app.env"
  grep -q '^SECRET_KEY=.' "$work/app.env"
  aws ecr get-login-password --region "$region" |
    sudo docker --config "$work" login --username AWS --password-stdin "$registry"
  sudo docker --config "$work" pull "$image"
  sudo docker stop flask-app
  sudo docker rename flask-app flask-previous
  healthy() {
    curl -fsS --max-time 8 http://127.0.0.1:5000/health |
      python3 -c 'import json,sys; d=json.load(sys.stdin); print(d); sys.exit(0 if d.get("status")=="healthy" and d.get("database")=="connected" else 1)'
  }
  if sudo docker run -d --name flask-app --network flask-network --restart unless-stopped \
      -p 5000:5000 --env-file "$work/app.env" "$image"; then
    for attempt in {1..15}; do
      if healthy && sleep 5 && healthy; then
        sudo docker rm flask-previous
        exit 0
      fi
      sleep 3
    done
  fi
  echo "Deployment failed. Restoring previous container."
  sudo docker rm -f flask-app || true
  sudo docker rename flask-previous flask-app
  sudo docker start flask-app
  exit 1
)
```

For a first deployment, complete the AWS prerequisites and use the MongoDB initialization block in the [workflow](.github/workflows/ci-cd.yml) with the original credentials supplied securely. The manual recovery block above requires an existing Flask container and a published image.

## Run the tests locally

With Docker Desktop running, execute these commands in PowerShell from the repository root. Use a disposable database because the fixture clears student records and drops the test database.

```powershell
docker network create flask-ci-test
docker run -d --name flask-ci-mongo --network flask-ci-test mongo:7.0
docker build -t flask-practice:local .
docker run --rm --network flask-ci-test -v "${PWD}:/app" -e MONGO_URI="mongodb://flask-ci-mongo:27017/test_student_db" -e SECRET_KEY="local-test-only" flask-practice:local python -m pytest -v
docker rm -fv flask-ci-mongo
docker network rm flask-ci-test
```

To verify a deployment from an allowed IP, open `http://<EC2_HOST>:5000/` and `http://<EC2_HOST>:5000/health`. The expected response is `{"database":"connected","status":"healthy"}`. Use sample student data for this HTTP demo.

## Setup screenshots

| Area | Evidence |
|---|---|
| Local Docker setup | [Image build](Screenshots/01_Docker_Build.png) · [Network](Screenshots/02_Docker_Network.png) · [Volume](Screenshots/03_MongoDB_Volume.png) |
| Local MongoDB | [Initial error](Screenshots/04_Error_creating_mongoDB_container.png) · [Running container](Screenshots/04_MongoDB_Container.png) · [Ping](Screenshots/05_MongoDB_Connectivity.png) · [Both containers](Screenshots/06_Flask_MongoDB_Containers.png) |
| Local application and tests | [Health](Screenshots/07_Application_Health.png) · [Student registration](Screenshots/08_Student_Registration.png) · [Original tests](Screenshots/09_Pytest_Result.png) · [Seven tests](Screenshots/10_Pytest_All_Cases.png) |
| AWS network | [VPC](Screenshots/VPC_availaiblity.png) · [Subnets](Screenshots/Subnets.png) · [Routes](Screenshots/Routes.png) |
| ECR and IAM | [Repository](Screenshots/11_AWS_ECR_Repository.png) · [ECR creation output](Screenshots/12_EC2_IAM.png) · [IAM role list](Screenshots/12_EC2_IAM_Role.png) · [Instance profile](Screenshots/13_EC2_Instance_Profile.png) · [Attached role](Screenshots/14_IAM_Role_Attached.png) |
| EC2 access | [Security group](Screenshots/15_EC2_Security_Group.png) · [Inbound rules](Screenshots/16_EC2_SSH_Inbound_Rules.png) · [Key pair](Screenshots/17_EC2_Key_Pair.png) · [Instance](Screenshots/18_EC2_Instance_Launch.png) · [SSH](Screenshots/19_EC2_SSH_Connection.png) |
| EC2 Docker setup | [Docker installation](Screenshots/20_EC2_Docker_Installation.png) · [ECR login](Screenshots/21_EC2_ECR_Login.png) · [Network](Screenshots/22_EC2_Docker_Network.png) · [Volume](Screenshots/23_EC2_MongoDB_Volume.png) · [MongoDB image](Screenshots/32_EC2_MongoDB_Image.png) |
| GitHub authentication | [OIDC provider](Screenshots/24_GitHub_OIDC_Provider.png) · [Trust policy](Screenshots/25_GitHub_IAM_Role.png) · [Push policy](Screenshots/26_GitHub_ECR_Permissions.png) · [Initial secrets](Screenshots/27_GitHub_Secrets.png) |
| SSH tunnel and secrets | [Endpoint](Screenshots/28_EC2_Instance_Connect_Endpoint.png) · [SSH rule](Screenshots/29_EC2_SSH_Endpoint_Rule.png) · [Tunnel policy](Screenshots/30_GitHub_SSH_Tunnel_Policy.png) · [All secrets](Screenshots/31_GitHub_All_Secrets.png) |

[MIT license](LICENSE)

