variable "subscription_id" {
  type = string
}

variable "location" {
  type    = string
  default = "australiaeast"
}

variable "prefix" {
  type    = string
  default = "qptai"
}

variable "capacity_sku" {
  type    = string
  default = "F2"
}

# Fabric capacity admins: member users (UPN) and the app's service principal (object id).
variable "capacity_admins" {
  type = list(string)
}

variable "business_hours" {
  type = object({
    enabled   = bool
    start     = number
    end       = number
    time_zone = string
    days      = list(string)
  })
  default = {
    enabled   = true
    start     = 8
    end       = 18
    time_zone = "E. Australia Standard Time"
    days      = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
  }
}

variable "budget_aud" {
  type    = number
  default = 200
}

variable "budget_alert_email" {
  type = string
}
