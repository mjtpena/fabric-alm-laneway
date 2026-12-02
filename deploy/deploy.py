"""Deploy workspace/ to one environment with fabric-cicd.

The same script runs on a laptop, in GitHub Actions and in Azure DevOps:
the pipeline only decides *when* and *as whom*; this decides *what*.

    python deploy/deploy.py --env test
"""
import argparse
import pathlib
import sys

from azure.identity import AzureCliCredential
from fabric_cicd import deploy_with_config

here = pathlib.Path(__file__).parent
ap = argparse.ArgumentParser()
ap.add_argument("--env", required=True, choices=["dev", "test", "prod"])
args = ap.parse_args()

result = deploy_with_config(
    config_file_path=str(here / "config.yml"),
    token_credential=AzureCliCredential(process_timeout=60),  # az login done by the pipeline (OIDC / WIF)
    environment=args.env,
)
print(f"deploy {args.env}: {result.status} - {result.message}")
sys.exit(0 if str(result.status).endswith("COMPLETED") else 1)
