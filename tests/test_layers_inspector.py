import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]
PACKAGES = {'dnspython', 'duckdb', 'fastmcp', 'mangum', 'maxminddb', 'PyJWT', 'whoisit'}


class LayersInspectorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as output:
            environment = os.environ.copy()
            environment['CDK_OUTDIR'] = output
            environment['CDK_CONTEXT_JSON'] = json.dumps(json.loads((ROOT / 'cdk.json').read_text())['context'])
            result = subprocess.run(
                [sys.executable, 'app.py'],
                cwd=ROOT, env=environment, capture_output=True, text=True
            )
            if result.returncode:
                raise RuntimeError(f'CDK synth failed:\n{result.stdout}\n{result.stderr}')
            cls.manifest = json.loads((Path(output) / 'manifest.json').read_text())
            cls.layers = json.loads((Path(output) / 'StacksetsLayers.template.json').read_text())
            cls.packages = json.loads((Path(output) / 'StacksetsPackages.template.json').read_text())
            cls.inspector = json.loads((Path(output) / 'StacksetsInspector.template.json').read_text())
            cls.notifications = json.loads(
                (Path(output) / 'StacksetsNotifications.template.json').read_text()
            )
            cls.organization = json.loads((Path(output) / 'StacksetsOrganization.template.json').read_text())

    def test_package_layers(self):
        layers = {
            resource['Properties']['LayerName']: resource['Properties']
            for resource in self.layers['Resources'].values()
            if resource['Type'] == 'AWS::Lambda::LayerVersion'
        }
        self.assertEqual(set(layers), PACKAGES)
        for name, layer in layers.items():
            self.assertEqual(layer['Content'], {
                'S3Bucket': 'packages-use2-lukach-io', 'S3Key': 'python3.13/' + name + '.zip'
            })
            self.assertEqual(layer['CompatibleArchitectures'], ['arm64'])
            self.assertEqual(layer['CompatibleRuntimes'], ['python3.13'])

    def test_package_builder_uses_python315_uv_layer(self):
        resources = self.packages['Resources']
        function = next(resource for resource in resources.values()
                        if resource['Type'] == 'AWS::Lambda::Function')
        properties = function['Properties']
        self.assertEqual(properties['Runtime'], 'python3.15')
        self.assertEqual(properties['Architectures'], ['arm64'])
        self.assertEqual(len(properties['Layers']), 1)
        layer_id = properties['Layers'][0]['Ref']
        layer = resources[layer_id]['Properties']
        self.assertEqual(layer['LayerName'], 'uv-python315')
        self.assertEqual(layer['Content'], {
            'S3Bucket': 'packages-use2-lukach-io', 'S3Key': 'python3.15/uv.zip'
        })
        self.assertEqual(layer['CompatibleArchitectures'], ['arm64'])
        self.assertEqual(layer['CompatibleRuntimes'], ['python3.15'])

    def test_inspector_functions_reference_each_layer_and_are_not_excluded(self):
        artifacts = self.manifest['artifacts']
        inspector = artifacts['StacksetsInspector']
        self.assertNotIn('InspectorExclusion', inspector['properties']['tags'])
        self.assertTrue({'StacksetsLayers', 'StacksetsPackages'} <= set(inspector['dependencies']))

        functions = {
            logical_id: resource for logical_id, resource in self.inspector['Resources'].items()
            if resource['Type'] == 'AWS::Lambda::Function'
        }
        self.assertEqual(len(functions), len(PACKAGES) + 1)
        referenced = set()
        for logical_id, function in functions.items():
            props = function['Properties']
            self.assertEqual(props['Runtime'], 'python3.13')
            self.assertEqual(props['Architectures'], ['arm64'])
            self.assertNotIn('InspectorExclusion', {tag['Key'] for tag in props['Tags']})
            self.assertEqual(len(props['Layers']), 1)
            reference = props['Layers'][0]['Fn::GetStackOutput']
            self.assertIn(reference['StackName'], ('StacksetsPackages', 'StacksetsLayers'))
            source = self.packages if reference['StackName'] == 'StacksetsPackages' else self.layers
            layer_id = source['Outputs'][reference['OutputName']]['Value']['Ref']
            layer = source['Resources'][layer_id]['Properties']
            name = layer['LayerName']
            self.assertEqual(layer['Content']['S3Key'], 'python3.13/' + name + '.zip')
            self.assertTrue(logical_id.startswith(name))
            self.assertEqual(props['FunctionName'], name)
            self.assertEqual(reference['StackName'], 'StacksetsPackages' if name == 'uv' else 'StacksetsLayers')
            self.assertEqual(props['Description'], layer['Description'])
            referenced.add(name)
        self.assertEqual(referenced, PACKAGES | {'uv'})

        role = next(resource for resource in self.inspector['Resources'].values()
                    if resource['Type'] == 'AWS::IAM::Role')
        self.assertIn({'Key': 'InspectorExclusion', 'Value': 'LambdaStandardScanning'},
                      role['Properties']['Tags'])
        for stack in ('StacksetsPackages', 'StacksetsOrganization'):
            self.assertEqual(artifacts[stack]['properties']['tags']['InspectorExclusion'],
                             'LambdaStandardScanning')
        for template in (self.packages, self.organization):
            function = next(resource for resource in template['Resources'].values()
                            if resource['Type'] == 'AWS::Lambda::Function')
            self.assertEqual(function['Properties']['Runtime'], 'python3.15')
            self.assertIn({'Key': 'InspectorExclusion', 'Value': 'LambdaStandardScanning'},
                          function['Properties']['Tags'])

    def test_inspector_findings_are_sent_to_sns(self):
        resources = self.notifications['Resources']
        topics = [
            resource for resource in resources.values()
            if resource['Type'] == 'AWS::SNS::Topic'
        ]
        rules = [
            resource for resource in resources.values()
            if resource['Type'] == 'AWS::Events::Rule'
        ]

        self.assertEqual(len(topics), 1)
        self.assertEqual(topics[0]['Properties']['TopicName'], 'stacksets-inspector-findings')
        self.assertEqual(len(rules), 1)
        self.assertEqual(rules[0]['Properties']['EventPattern'], {
            'source': ['aws.inspector2'],
            'detail-type': ['Inspector2 Finding']
        })
        self.assertEqual(len(rules[0]['Properties']['Targets']), 1)
        topic_id = next(
            logical_id for logical_id, resource in resources.items()
            if resource['Type'] == 'AWS::SNS::Topic'
        )
        self.assertEqual(
            rules[0]['Properties']['Targets'][0]['Arn'],
            {'Ref': topic_id}
        )
        self.assertEqual(
            self.notifications['Outputs']['InspectorFindingsTopicArn']['Value'],
            {'Ref': topic_id}
        )


if __name__ == '__main__':
    unittest.main()
