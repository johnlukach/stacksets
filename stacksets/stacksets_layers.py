import datetime

from aws_cdk import (
    RemovalPolicy,
    Stack,
    aws_lambda as _lambda,
    aws_s3 as _s3
)

from constructs import Construct


class StacksetsLayers(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        bucket = _s3.Bucket.from_bucket_name(
            self, 'use2',
            bucket_name = 'packages-use2-lukach-io'
        )

        self.layers = {}
        for package in ('dnspython', 'duckdb', 'fastmcp', 'mangum', 'maxminddb', 'PyJWT', 'whoisit'):
            self.layers[package] = _lambda.LayerVersion(
                self, package,
                layer_version_name = package,
                description = datetime.datetime.now().strftime('%Y-%m-%d')+' Python 3.13 deployment',
                code = _lambda.Code.from_bucket(
                    bucket = bucket,
                    key = 'python3.13/'+package+'.zip'
                ),
                compatible_architectures = [
                    _lambda.Architecture.ARM_64
                ],
                compatible_runtimes = [
                    _lambda.Runtime.PYTHON_3_13
                ],
                removal_policy = RemovalPolicy.DESTROY
            )
