import os
import unittest

os.environ.setdefault('JSII_RUNTIME_PACKAGE_CACHE_ROOT', os.path.expanduser('~/.jsii-package-cache'))

from aws_cdk import App, Environment
from aws_cdk.assertions import Template

from stacksets.stacksets_stack import StacksetsStack


class StacksetsRunnerTest(unittest.TestCase):
    def test_codebuild_runner_uses_existing_connection_and_webhook(self):
        app = App()
        stack = StacksetsStack(
            app, 'StacksetsStack',
            env=Environment(account='123456789012', region='us-east-2'),
        )
        resources = Template.from_stack(stack).to_json()['Resources']

        project = next(
            resource for resource in resources.values()
            if resource['Type'] == 'AWS::CodeBuild::Project'
        )['Properties']
        self.assertEqual(project['Name'], 'stacksets')
        self.assertEqual(project['Source']['Auth'], {
            'Type': 'CODECONNECTIONS',
            'Resource': {'Ref': 'GitHubConnectionArn'},
        })
        self.assertEqual(project['Triggers'], {
            'Webhook': True,
            'FilterGroups': [[{'Pattern': 'WORKFLOW_JOB_QUEUED', 'Type': 'EVENT'}]],
        })

        runner_role = next(
            resource['Properties'] for resource in resources.values()
            if resource['Type'] == 'AWS::IAM::Role'
            and any(
                policy['PolicyName'] == 'Connection'
                for policy in resource['Properties'].get('Policies', [])
            )
        )
        connection_policy = next(
            policy for policy in runner_role['Policies']
            if policy['PolicyName'] == 'Connection'
        )
        statement = connection_policy['PolicyDocument']['Statement'][0]
        self.assertEqual(statement['Resource'], {'Ref': 'GitHubConnectionArn'})
        self.assertEqual(set(statement['Action']), {
            'codeconnections:GetConnection',
            'codeconnections:GetConnectionToken',
            'codeconnections:UseConnection',
        })


if __name__ == '__main__':
    unittest.main()
