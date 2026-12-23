#!/usr/bin/env python3
import os

# Keep the jsii cache outside potentially group-writable XDG cache directories.
os.environ.setdefault('JSII_RUNTIME_PACKAGE_CACHE_ROOT', os.path.expanduser('~/.jsii-package-cache'))

import aws_cdk as cdk

from stacksets.stacksets_bucketuse1 import StackSetsBucketUse1
from stacksets.stacksets_bucketuse2 import StackSetsBucketUse2
from stacksets.stacksets_bucketusw2 import StackSetsBucketUsw2
from stacksets.stacksets_organization import StacksetsOrganization
from stacksets.stacksets_packages import StacksetsPackages
from stacksets.stacksets_layers import StacksetsLayers
from stacksets.stacksets_inspector import StacksetsInspector
from stacksets.stacksets_notifications import StacksetsNotifications
from stacksets.stacksets_stack import StacksetsStack

app = cdk.App()

StackSetsBucketUse1(
    app, 'StackSetsBucketUse1',
    env = cdk.Environment(
        account = os.getenv('CDK_DEFAULT_ACCOUNT'),
        region = 'us-east-1'
    ),
    synthesizer = cdk.DefaultStackSynthesizer(
        qualifier = 'lukach'
    )
)

StackSetsBucketUse2(
    app, 'StackSetsBucketUse2',
    env = cdk.Environment(
        account = os.getenv('CDK_DEFAULT_ACCOUNT'),
        region = 'us-east-2'
    ),
    synthesizer = cdk.DefaultStackSynthesizer(
        qualifier = 'lukach'
    )
)

StackSetsBucketUsw2(
    app, 'StackSetsBucketUsw2',
    env = cdk.Environment(
        account = os.getenv('CDK_DEFAULT_ACCOUNT'),
        region = 'us-west-2'
    ),
    synthesizer = cdk.DefaultStackSynthesizer(
        qualifier = 'lukach'
    )
)

StacksetsOrganization(
    app, 'StacksetsOrganization',
    env = cdk.Environment(
        account = os.getenv('CDK_DEFAULT_ACCOUNT'),
        region = 'us-east-2'
    ),
    synthesizer = cdk.DefaultStackSynthesizer(
        qualifier = 'lukach'
    )
)

packages = StacksetsPackages(
    app, 'StacksetsPackages',
    env = cdk.Environment(
        account = os.getenv('CDK_DEFAULT_ACCOUNT'),
        region = 'us-east-2'
    ),
    synthesizer = cdk.DefaultStackSynthesizer(
        qualifier = 'lukach'
    )
)

layers = StacksetsLayers(
    app, 'StacksetsLayers',
    env = cdk.Environment(
        account = os.getenv('CDK_DEFAULT_ACCOUNT'),
        region = 'us-east-2'
    ),
    synthesizer = cdk.DefaultStackSynthesizer(
        qualifier = 'lukach'
    )
)

StacksetsInspector(
    app, 'StacksetsInspector',
    layers = {**layers.layers, 'uv': packages.uv},
    env = cdk.Environment(
        account = os.getenv('CDK_DEFAULT_ACCOUNT'),
        region = 'us-east-2'
    ),
    synthesizer = cdk.DefaultStackSynthesizer(
        qualifier = 'lukach'
    )
)

StacksetsNotifications(
    app, 'StacksetsNotifications',
    env = cdk.Environment(
        account = os.getenv('CDK_DEFAULT_ACCOUNT'),
        region = 'us-east-2'
    ),
    synthesizer = cdk.DefaultStackSynthesizer(
        qualifier = 'lukach'
    )
)

StacksetsStack(
    app, 'StacksetsStack',
    env = cdk.Environment(
        account = os.getenv('CDK_DEFAULT_ACCOUNT'),
        region = 'us-east-2'
    ),
    synthesizer = cdk.DefaultStackSynthesizer(
        qualifier = 'lukach'
    )
)

cdk.Tags.of(app).add('Alias','stacksets')
cdk.Tags.of(app).add('GitHub','https://github.com/johnlukach/stacksets')
cdk.Tags.of(app).add('InspectorExclusion','LambdaStandardScanning')
cdk.Tags.of(app).add('Org','lukach.io')

app.synth()