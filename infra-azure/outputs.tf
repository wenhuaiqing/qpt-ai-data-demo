output "resource_group" {
  value = azurerm_resource_group.main.name
}

output "capacity_id" {
  value = azurerm_fabric_capacity.main.id
}

output "capacity_name" {
  value = azurerm_fabric_capacity.main.name
}

output "storage_account" {
  value = azurerm_storage_account.docs.name
}

output "search_service" {
  value = azurerm_search_service.main.name
}

output "openai_account" {
  value = azurerm_cognitive_account.openai.name
}

output "openai_endpoint" {
  value = azurerm_cognitive_account.openai.endpoint
}

output "chat_deployment" {
  value = azurerm_cognitive_deployment.chat.name
}

output "embed_deployment" {
  value = azurerm_cognitive_deployment.embed.name
}
