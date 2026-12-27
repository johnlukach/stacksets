from aws_cdk import (
    Duration,
    RemovalPolicy,
    Stack,
    Aws,
    aws_events as _events,
    aws_events_targets as _targets,
    aws_iam as _iam,
    aws_lambda as _lambda,
    aws_logs as _logs,
    aws_s3 as _s3
)

from constructs import Construct

class StacksetsOrganization(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

    ### S3 BUCKET ###

        bucket = _s3.Bucket.from_bucket_name(
            self, 'bucket',
            bucket_name = 'stacksets-deployment-lukach-io'
        )

    ### IAM ROLE ###

        role = _iam.Role(
            self, 'role',
            assumed_by = _iam.ServicePrincipal(
                'lambda.amazonaws.com'
            )
        )

        role.add_managed_policy(
            _iam.ManagedPolicy.from_aws_managed_policy_name(
                'service-role/AWSLambdaBasicExecutionRole'
            )
        )

        role.add_to_policy(
            _iam.PolicyStatement(
                actions = [
                    's3:PutObject',
                    's3:GetObject'
                ],
                resources = [
                    bucket.arn_for_objects('*')
                ]
            )
        )

        role.add_to_policy(
            _iam.PolicyStatement(
                actions = [
                    'organizations:DescribeOrganization',
                    'organizations:ListAccounts',
                    'organizations:ListDelegatedAdministrators',
                ],
                resources = [
                    '*'
                ]
            )
        )

        role.add_to_policy(
            _iam.PolicyStatement(
                actions = [
                    'ssm:GetParameter'
                ],
                resources = [
                    'arn:'+Aws.PARTITION+':ssm:us-east-2:'+self.account+':parameter/organization/ou'
                ]
            )
        )

        role.add_to_policy(
            _iam.PolicyStatement(
                actions = [
                    'cloudformation:UpdateStackSet'
                ],
                resources = [
                    'arn:'+Aws.PARTITION+':cloudformation:us-east-2:*:stackset/organizations:*',
                    'arn:'+Aws.PARTITION+':cloudformation::*:stackset-target/organizations:*/*',
                    'arn:'+Aws.PARTITION+':cloudformation:us-east-1::type/resource/AWS-SSM-Parameter',
                    'arn:'+Aws.PARTITION+':cloudformation:us-east-2::type/resource/AWS-SSM-Parameter',
                    'arn:'+Aws.PARTITION+':cloudformation:us-west-2::type/resource/AWS-SSM-Parameter'
                ]
            )
        )

    ### LAMBDA FUNCTION ###

        compute = _lambda.Function(
            self, 'compute',
            runtime = _lambda.Runtime.PYTHON_3_15,
            architecture = _lambda.Architecture.ARM_64,
            code = _lambda.Code.from_asset('organization'),
            timeout = Duration.seconds(900),
            handler = 'organization.handler',
            environment = dict(
                S3_BUCKET = bucket.bucket_name
            ),
            memory_size = 256,
            role = role
        )

        logs = _logs.LogGroup(
            self, 'logs',
            log_group_name = '/aws/lambda/'+compute.function_name,
            retention = _logs.RetentionDays.ONE_WEEK,
            removal_policy = RemovalPolicy.DESTROY
        )

        event = _events.Rule(
            self, 'event',
            schedule = _events.Schedule.cron(
                minute = '0',
                hour = '10',
                month = '*',
                week_day = 'SUN',
                year = '*'
            )
        )

        event.add_target(
            _targets.LambdaFunction(compute)
        )
