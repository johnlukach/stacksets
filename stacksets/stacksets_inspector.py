import datetime

from aws_cdk import (
    Stack,
    Tags,
    aws_iam as _iam,
    aws_lambda as _lambda
)

from constructs import Construct


class StacksetsInspector(Stack):

    def __init__(self, scope: Construct, construct_id: str, *, layers: dict[str, _lambda.ILayerVersion], **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        Tags.of(self).remove('InspectorExclusion')

        role = _iam.Role(
            self, 'role',
            assumed_by = _iam.ServicePrincipal('lambda.amazonaws.com'),
            managed_policies = [
                _iam.ManagedPolicy.from_aws_managed_policy_name('service-role/AWSLambdaBasicExecutionRole')
            ]
        )
        Tags.of(role).add('InspectorExclusion', 'LambdaStandardScanning', priority = 300)

        for package, layer in layers.items():
            _lambda.Function(
                self, package,
                function_name = package,
                description = datetime.datetime.now().strftime('%Y-%m-%d')+' Python 3.13 deployment',
                runtime = _lambda.Runtime.PYTHON_3_13,
                architecture = _lambda.Architecture.ARM_64,
                code = _lambda.Code.from_inline('def handler(event, context):\n    return None\n'),
                handler = 'index.handler',
                role = role,
                layers = [layer]
            )
