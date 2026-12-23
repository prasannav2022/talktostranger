terraform {
  required_version = ">= 1.5.0, < 2.0"
  required_providers {
    oci = {
      source  = "oracle/oci"
      version = "~> 7.0"
    }
  }
}

variable "region" { type = string }
variable "compartment_ocid" { type = string }
variable "tenancy_ocid" { type = string }

provider "oci" {
  region = var.region
}
