# Azure for the QPT AI and data demo (a job-application portfolio demo;
# not affiliated with QPT; all data synthetic).
#
# One resource group holds everything, so deleting it removes the lot:
#   - a Fabric F2 capacity, running 08:00-18:00 on weekdays (Brisbane) and
#     suspended otherwise by two Logic Apps
#   - a monthly budget alert
#   - policy PDFs, Azure AI Search and Azure OpenAI (ai.tf)
# Later phases add the web app here.
#
# State is local: one operator, one portfolio deployment.

terraform {
  required_version = ">= 1.7"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }
}

provider "azurerm" {
  features {}
  subscription_id = var.subscription_id
}

resource "azurerm_resource_group" "main" {
  name     = "rg-trustee-ai"
  location = var.location
  tags = {
    purpose = "portfolio-demo"
    data    = "synthetic"
  }
}
