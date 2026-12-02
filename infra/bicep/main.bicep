// Field-service agent on Azure: AKS (workload identity, KEDA, managed Prometheus), Azure OpenAI in two regions
// (provisioned throughput + pay-as-you-go), Azure AI Search with semantic ranking, Service Bus case queue,
// Key Vault, Container Registry, Log Analytics and Application Insights. No keys leave Azure: pods use a
// federated managed identity; local auth is off on OpenAI and Service Bus.
targetScope = 'resourceGroup'

@description('Short name prefix for every resource')
@minLength(3)
@maxLength(10)
param prefix string = 'fsa'

param location string = resourceGroup().location

@description('Second region for Azure OpenAI fail-over')
param secondaryLocation string = 'swedencentral'

@description('Provisioned throughput units for the main deployment; 0 skips the reservation')
@minValue(0)
param ptuCapacity int = 50

@description('Pay-as-you-go capacity in thousands of tokens per minute, per region')
param paygCapacityK int = 1000

param secondaryCapacityK int = 2400
param modelName string = 'gpt-4o'
param modelVersion string = '2024-11-20'
param fastModelName string = 'gpt-4o-mini'
param fastModelVersion string = '2024-07-18'
param aksNodeCount int = 3
param aksVmSize string = 'Standard_D4ds_v5'

@description('Kubernetes namespace and service account the agent pods run as')
param k8sNamespace string = 'field-service'
param k8sServiceAccount string = 'fsa-agent'

var suffix = uniqueString(resourceGroup().id)
var tags = {
  app: 'field-service-agent'
  'managed-by': 'bicep'
}

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: '${prefix}-logs-${suffix}'
  location: location
  tags: tags
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: '${prefix}-appi-${suffix}'
  location: location
  tags: tags
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logs.id
    DisableLocalAuth: true
  }
}

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${prefix}-agent-id'
  location: location
  tags: tags
}

resource openaiPrimary 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: '${prefix}-aoai-${suffix}'
  location: location
  tags: tags
  kind: 'OpenAI'
  sku: { name: 'S0' }
  properties: {
    customSubDomainName: '${prefix}-aoai-${suffix}'
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
  }
}

resource mainPtu 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = if (ptuCapacity > 0) {
  parent: openaiPrimary
  name: 'main-ptu'
  sku: {
    name: 'ProvisionedManaged'
    capacity: ptuCapacity
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: modelName
      version: modelVersion
    }
  }
}

resource mainPayg 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: openaiPrimary
  name: 'main-payg'
  sku: {
    name: 'Standard'
    capacity: paygCapacityK
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: modelName
      version: modelVersion
    }
    raiPolicyName: 'Microsoft.DefaultV2'
  }
  dependsOn: [mainPtu]
}

resource fast 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: openaiPrimary
  name: 'fast'
  sku: {
    name: 'Standard'
    capacity: 300
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: fastModelName
      version: fastModelVersion
    }
  }
  dependsOn: [mainPayg]
}

resource openaiSecondary 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: '${prefix}-aoai2-${suffix}'
  location: secondaryLocation
  tags: tags
  kind: 'OpenAI'
  sku: { name: 'S0' }
  properties: {
    customSubDomainName: '${prefix}-aoai2-${suffix}'
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
  }
}

resource secondaryPayg 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: openaiSecondary
  name: 'main-payg'
  sku: {
    name: 'Standard'
    capacity: secondaryCapacityK
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: modelName
      version: modelVersion
    }
  }
}

resource search 'Microsoft.Search/searchServices@2024-06-01-preview' = {
  name: '${prefix}-search-${suffix}'
  location: location
  tags: tags
  sku: { name: 'standard' }
  properties: {
    replicaCount: 2
    partitionCount: 1
    semanticSearch: 'standard'
    disableLocalAuth: false
    authOptions: {
      aadOrApiKey: { aadAuthFailureMode: 'http401WithBearerChallenge' }
    }
  }
}

resource bus 'Microsoft.ServiceBus/namespaces@2022-10-01-preview' = {
  name: '${prefix}-bus-${suffix}'
  location: location
  tags: tags
  sku: {
    name: 'Standard'
    tier: 'Standard'
  }
  properties: {
    disableLocalAuth: true
  }
}

resource casesQueue 'Microsoft.ServiceBus/namespaces/queues@2022-10-01-preview' = {
  parent: bus
  name: 'cases'
  properties: {
    lockDuration: 'PT2M'
    maxDeliveryCount: 5
    deadLetteringOnMessageExpiration: true
    defaultMessageTimeToLive: 'P2D'
  }
}

resource vault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: '${prefix}-kv-${suffix}'
  location: location
  tags: tags
  properties: {
    tenantId: subscription().tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 30
    enablePurgeProtection: true
  }
}

resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: '${prefix}acr${suffix}'
  location: location
  tags: tags
  sku: { name: 'Standard' }
  properties: { adminUserEnabled: false }
}

resource aks 'Microsoft.ContainerService/managedClusters@2024-09-01' = {
  name: '${prefix}-aks'
  location: location
  tags: tags
  identity: { type: 'SystemAssigned' }
  properties: {
    dnsPrefix: '${prefix}-aks'
    agentPoolProfiles: [
      {
        name: 'system'
        mode: 'System'
        count: aksNodeCount
        vmSize: aksVmSize
        osType: 'Linux'
        osSKU: 'AzureLinux'
        availabilityZones: ['1', '2', '3']
        enableAutoScaling: true
        minCount: aksNodeCount
        maxCount: aksNodeCount * 3
      }
    ]
    networkProfile: {
      networkPlugin: 'azure'
      networkPluginMode: 'overlay'
      networkPolicy: 'cilium'
      networkDataplane: 'cilium'
    }
    oidcIssuerProfile: { enabled: true }
    securityProfile: {
      workloadIdentity: { enabled: true }
    }
    workloadAutoScalerProfile: {
      keda: { enabled: true }
    }
    azureMonitorProfile: {
      metrics: { enabled: true }
    }
    addonProfiles: {
      azureKeyvaultSecretsProvider: {
        enabled: true
        config: { enableSecretRotation: 'true' }
      }
      omsagent: {
        enabled: true
        config: { logAnalyticsWorkspaceResourceID: logs.id }
      }
    }
    disableLocalAccounts: true
    aadProfile: {
      managed: true
      enableAzureRBAC: true
    }
  }
}

resource federation 'Microsoft.ManagedIdentity/userAssignedIdentities/federatedIdentityCredentials@2023-01-31' = {
  parent: identity
  name: 'aks-${k8sServiceAccount}'
  properties: {
    issuer: aks.properties.oidcIssuerProfile.issuerURL
    subject: 'system:serviceaccount:${k8sNamespace}:${k8sServiceAccount}'
    audiences: ['api://AzureADTokenExchange']
  }
}

// Built-in role definition ids
var roles = {
  openaiUser: '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'
  searchIndexReader: '1407120a-92aa-4202-b7e9-c0e197c71c8f'
  busReceiver: '4f6d3b9b-027b-4f4c-9142-0e5a2a2247e0'
  busSender: '69a216fc-b8fb-44d8-bc22-1f3c2cd27a39'
  kvSecretsUser: '4633458b-17de-408a-b874-0445c86b69e6'
  acrPull: '7f951dda-4ed3-4680-a7ca-43fe172d538d'
}

resource openaiUserPrimary 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: openaiPrimary
  name: guid(openaiPrimary.id, identity.id, roles.openaiUser)
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.openaiUser)
  }
}

resource openaiUserSecondary 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: openaiSecondary
  name: guid(openaiSecondary.id, identity.id, roles.openaiUser)
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.openaiUser)
  }
}

resource searchReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: search
  name: guid(search.id, identity.id, roles.searchIndexReader)
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.searchIndexReader)
  }
}

resource busReceive 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: casesQueue
  name: guid(casesQueue.id, identity.id, roles.busReceiver)
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.busReceiver)
  }
}

resource busSend 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: casesQueue
  name: guid(casesQueue.id, identity.id, roles.busSender)
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.busSender)
  }
}

resource vaultSecrets 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: vault
  name: guid(vault.id, identity.id, roles.kvSecretsUser)
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.kvSecretsUser)
  }
}

resource kubeletPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: registry
  name: guid(registry.id, aks.id, roles.acrPull)
  properties: {
    principalId: aks.properties.identityProfile.kubeletidentity.objectId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.acrPull)
  }
}

output openaiPrimaryEndpoint string = openaiPrimary.properties.endpoint
output openaiSecondaryEndpoint string = openaiSecondary.properties.endpoint
output searchEndpoint string = 'https://${search.name}.search.windows.net'
output serviceBusNamespace string = bus.name
output keyVaultName string = vault.name
output registryLoginServer string = registry.properties.loginServer
output agentClientId string = identity.properties.clientId
output appInsightsConnectionString string = appInsights.properties.ConnectionString
output aksName string = aks.name
