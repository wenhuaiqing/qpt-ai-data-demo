# A tripwire, not a cap: Azure budgets only notify. Planned spend is the F2
# capacity in business hours (about US$80 a month); the budget is reached only
# by something unplanned, such as the capacity left running around the clock.
resource "azurerm_consumption_budget_resource_group" "main" {
  name              = "budget-${var.prefix}-monthly"
  resource_group_id = azurerm_resource_group.main.id
  amount            = var.budget_aud
  time_grain        = "Monthly"

  time_period {
    start_date = formatdate("YYYY-MM-01'T'00:00:00Z", plantimestamp())
  }

  notification {
    enabled        = true
    threshold      = 80
    operator       = "GreaterThan"
    threshold_type = "Actual"
    contact_emails = [var.budget_alert_email]
  }

  notification {
    enabled        = true
    threshold      = 100
    operator       = "GreaterThan"
    threshold_type = "Forecasted"
    contact_emails = [var.budget_alert_email]
  }

  lifecycle {
    ignore_changes = [time_period]
  }
}
