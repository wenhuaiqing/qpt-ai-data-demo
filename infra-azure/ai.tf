# Phase 3: policy documents, search and models.
#
#   - a storage account with one private container for the policy PDFs
#   - Azure AI Search, Free tier (no charge; one per subscription)
#   - Azure OpenAI with two regional Standard deployments, so prompts and
#     documents are processed in Australia East, not routed to other regions
#
# The Free search tier cannot use a managed identity to reach other services,
# so the indexer reads blobs with a connection string and the skillset calls
# Azure OpenAI with a key. Scripts read keys from Azure at run time; none is
# written to disk or to Terraform outputs.

resource "azurerm_storage_account" "docs" {
  name                            = "st${var.prefix}docs"
  resource_group_name             = azurerm_resource_group.main.name
  location                        = azurerm_resource_group.main.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
  tags                            = azurerm_resource_group.main.tags
}

resource "azurerm_storage_container" "policies" {
  name                  = "policies"
  storage_account_id    = azurerm_storage_account.docs.id
  container_access_type = "private"
}

resource "azurerm_search_service" "main" {
  name                = "srch-${var.prefix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  sku                 = "free"
  # Keys or Entra sign-in. Scripts and the Copilot Studio connection use keys;
  # the Fabric data agent queries the index as the signed-in user, so that
  # user needs a data-plane role below.
  local_authentication_enabled = true
  authentication_failure_mode  = "http401WithBearerChallenge"
  tags                         = azurerm_resource_group.main.tags
}

# Read-only access to the indexes for people who use the Fabric data agent's
# policy source. Search Index Data Reader cannot change an index.
resource "azurerm_role_assignment" "search_readers" {
  for_each             = toset(var.search_readers)
  scope                = azurerm_search_service.main.id
  role_definition_name = "Search Index Data Reader"
  principal_id         = each.value
}

resource "azurerm_cognitive_account" "openai" {
  name                  = "aoai-${var.prefix}"
  resource_group_name   = azurerm_resource_group.main.name
  location              = azurerm_resource_group.main.location
  kind                  = "OpenAI"
  sku_name              = "S0"
  custom_subdomain_name = "aoai-${var.prefix}-trustee"
  tags                  = azurerm_resource_group.main.tags
}

resource "azurerm_cognitive_deployment" "chat" {
  name                 = var.chat_model.name
  cognitive_account_id = azurerm_cognitive_account.openai.id
  model {
    format  = "OpenAI"
    name    = var.chat_model.name
    version = var.chat_model.version
  }
  sku {
    name     = "Standard"
    capacity = var.chat_model.capacity
  }
}

resource "azurerm_cognitive_deployment" "embed" {
  name                 = "text-embedding-3-small"
  cognitive_account_id = azurerm_cognitive_account.openai.id
  model {
    format  = "OpenAI"
    name    = "text-embedding-3-small"
    version = "1"
  }
  sku {
    name     = "Standard"
    capacity = var.embed_capacity
  }
  depends_on = [azurerm_cognitive_deployment.chat]
}

# Authors who add the index to a Fabric data agent. Microsoft's setup page asks
# for Search Index Data Contributor (it can add or change documents) as well as
# Reader (authors are also listed in search_readers); the Azure Reader role lets the data agent's dialog see the service
# (name and settings only, no keys or data). Staff get search_readers only.
locals {
  search_author_roles = {
    for pair in setproduct(var.search_authors, ["Search Index Data Contributor", "Reader"]) :
    "${pair[0]}|${pair[1]}" => { principal = pair[0], role = pair[1] }
  }
}

resource "azurerm_role_assignment" "search_authors" {
  for_each             = local.search_author_roles
  scope                = azurerm_search_service.main.id
  role_definition_name = each.value.role
  principal_id         = each.value.principal
}
