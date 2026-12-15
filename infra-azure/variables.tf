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

# Regional Standard deployments (Australia East). Capacity is thousands of tokens per minute.
variable "chat_model" {
  type = object({
    name     = string
    version  = string
    capacity = number
  })
  default = {
    name     = "gpt-4.1-mini"
    version  = "2025-04-14"
    capacity = 30
  }
}

variable "embed_capacity" {
  type    = number
  default = 30
}

variable "search_readers" {
  description = "Entra object ids given Search Index Data Reader on the search service (Fabric data agent users)."
  type        = list(string)
  default     = []
}

variable "search_authors" {
  description = "Entra object ids who add the search index to a Fabric data agent (Search Index Data Contributor and Azure Reader; list them in search_readers too)."
  type        = list(string)
  default     = []
}
