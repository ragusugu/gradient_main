// Dedicated embedding deployment; existing chat deployments remain untouched.
param accountName string = 'llmmodelsathya'
param deploymentName string = 'media-assistant-embedding'

resource foundry 'Microsoft.CognitiveServices/accounts@2024-10-01' existing = {
  name: accountName
}

resource embedding 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: foundry
  name: deploymentName
  sku: {
    name: 'Standard'
    capacity: 120
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'text-embedding-3-small'
      version: '1'
    }
    versionUpgradeOption: 'NoAutoUpgrade'
  }
}

output deployment string = embedding.name
