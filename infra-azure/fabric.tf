# Fabric capacity: lakehouse, notebooks, semantic model, report, Copilot.
# F2 is the smallest paid SKU; Copilot and app-owns-data embedding both run on it.
resource "azurerm_fabric_capacity" "main" {
  name                   = "fc${var.prefix}"
  resource_group_name    = azurerm_resource_group.main.name
  location               = azurerm_resource_group.main.location
  administration_members = var.capacity_admins

  sku {
    name = var.capacity_sku
    tier = "Fabric"
  }

  # The schedule suspends and resumes the capacity; Terraform must not fight it.
  lifecycle {
    ignore_changes = [tags]
  }
}

# Business hours: resume at the start of the day, suspend at the end.
# A suspended capacity bills nothing; the embedded report and "ask the data"
# are down while it is suspended, and the site says so.
locals {
  capacity_schedule = var.business_hours.enabled ? {
    resume  = var.business_hours.start
    suspend = var.business_hours.end
  } : {}
}

resource "azurerm_logic_app_workflow" "capacity" {
  for_each            = local.capacity_schedule
  name                = "logic-${var.prefix}-capacity-${each.key}"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name

  identity {
    type = "SystemAssigned"
  }
}

# Scoped to the capacity alone: the schedule can change nothing else.
resource "azurerm_role_assignment" "capacity" {
  for_each             = local.capacity_schedule
  scope                = azurerm_fabric_capacity.main.id
  role_definition_name = "Contributor"
  principal_id         = azurerm_logic_app_workflow.capacity[each.key].identity[0].principal_id
}

resource "azurerm_logic_app_trigger_recurrence" "capacity" {
  for_each     = local.capacity_schedule
  name         = "weekdays"
  logic_app_id = azurerm_logic_app_workflow.capacity[each.key].id
  frequency    = "Week"
  interval     = 1
  time_zone    = var.business_hours.time_zone

  schedule {
    on_these_days    = var.business_hours.days
    at_these_hours   = [each.value]
    at_these_minutes = [0]
  }
}

resource "azurerm_logic_app_action_custom" "capacity" {
  for_each     = local.capacity_schedule
  name         = each.key
  logic_app_id = azurerm_logic_app_workflow.capacity[each.key].id

  body = jsonencode({
    type = "Http"
    inputs = {
      method = "POST"
      uri    = "https://management.azure.com${azurerm_fabric_capacity.main.id}/${each.key}?api-version=2023-11-01"
      authentication = {
        type     = "ManagedServiceIdentity"
        audience = "https://management.azure.com/"
      }
      retryPolicy = { type = "exponential", count = 4, interval = "PT1M" }
    }
    runAfter = {}
  })
}
