output "resource_group" {
  value = azurerm_resource_group.main.name
}

output "capacity_id" {
  value = azurerm_fabric_capacity.main.id
}

output "capacity_name" {
  value = azurerm_fabric_capacity.main.name
}
