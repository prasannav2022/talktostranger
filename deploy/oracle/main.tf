# This stack creates an isolated host. Never put application secrets in Terraform.
variable "ssh_public_key" {
  type        = string
  description = "One OpenSSH public key for the Ubuntu administrator"
  validation {
    condition     = can(regex("^(ssh-rsa|ssh-ed25519) [A-Za-z0-9+/=]+( [^\\r\\n]*)?$", trimspace(var.ssh_public_key)))
    error_message = "Enter a single RSA or Ed25519 public key."
  }
}
variable "admin_ipv4_cidr" {
  type        = string
  description = "A single trusted IPv4 address followed by /32"
  validation {
    condition     = can(cidrnetmask(var.admin_ipv4_cidr)) && endswith(var.admin_ipv4_cidr, "/32")
    error_message = "SSH must be limited to one administrator address."
  }
}
variable "ad_number" {
  description = "Home-region availability domain number, starting at 1"
  type        = number
  default     = 1
}

data "oci_identity_region_subscriptions" "regions" {
  tenancy_id = var.tenancy_ocid
}
data "oci_identity_availability_domains" "ads" {
  compartment_id = var.tenancy_ocid
}
data "oci_core_images" "ubuntu" {
  compartment_id           = var.compartment_ocid
  operating_system         = "Canonical Ubuntu"
  operating_system_version = "24.04"
  shape                    = "VM.Standard.A1.Flex"
  sort_by                  = "TIMECREATED"
  sort_order               = "DESC"
  state                    = "AVAILABLE"
  filter {
    name   = "display_name"
    values = ["^Canonical-Ubuntu-24[.]04-aarch64-.*"]
    regex  = true
  }
}

locals {
  home_region = one([for r in data.oci_identity_region_subscriptions.regions.region_subscriptions : r.region_name if r.is_home_region])
  ingress = {
    "22"  = var.admin_ipv4_cidr
    "80"  = "0.0.0.0/0"
    "443" = "0.0.0.0/0"
  }
}

resource "oci_core_vcn" "app" {
  compartment_id = var.compartment_ocid
  cidr_blocks    = ["10.84.0.0/16"]
  display_name   = "vibetalk-beta"
  lifecycle {
    precondition {
      condition     = var.region == local.home_region
      error_message = "This stack runs only in the tenancy home region. Check remaining Always Free allowances before applying."
    }
  }
}

resource "oci_core_internet_gateway" "public" {
  compartment_id = var.compartment_ocid
  display_name   = "vibetalk-internet"
  vcn_id         = oci_core_vcn.app.id
  enabled        = true
}
resource "oci_core_route_table" "public" {
  compartment_id = var.compartment_ocid
  display_name   = "vibetalk-routes"
  vcn_id         = oci_core_vcn.app.id
  route_rules {
    destination       = "0.0.0.0/0"
    destination_type  = "CIDR_BLOCK"
    network_entity_id = oci_core_internet_gateway.public.id
  }
}
resource "oci_core_security_list" "public" {
  compartment_id = var.compartment_ocid
  display_name   = "vibetalk-web"
  vcn_id         = oci_core_vcn.app.id
  egress_security_rules {
    protocol    = "all"
    destination = "0.0.0.0/0"
  }
  dynamic "ingress_security_rules" {
    for_each = local.ingress
    content {
      protocol = "6"
      source   = ingress_security_rules.value
      tcp_options {
        min = tonumber(ingress_security_rules.key)
        max = tonumber(ingress_security_rules.key)
      }
    }
  }
  ingress_security_rules {
    protocol = "1"
    source   = "0.0.0.0/0"
    icmp_options {
      type = 3
      code = 4
    }
  }
}
resource "oci_core_subnet" "web" {
  compartment_id             = var.compartment_ocid
  display_name               = "vibetalk-subnet"
  cidr_block                 = "10.84.1.0/24"
  vcn_id                     = oci_core_vcn.app.id
  route_table_id             = oci_core_route_table.public.id
  security_list_ids          = [oci_core_security_list.public.id]
  prohibit_public_ip_on_vnic = false
}

resource "oci_core_instance" "host" {
  compartment_id      = var.compartment_ocid
  availability_domain = data.oci_identity_availability_domains.ads.availability_domains[var.ad_number - 1].name
  display_name        = "vibetalk-beta"
  shape               = "VM.Standard.A1.Flex"
  shape_config {
    ocpus         = 2
    memory_in_gbs = 12
  }
  create_vnic_details {
    subnet_id        = oci_core_subnet.web.id
    assign_public_ip = true
  }
  source_details {
    source_type             = "image"
    source_id               = data.oci_core_images.ubuntu.images[0].id
    boot_volume_size_in_gbs = 50
    boot_volume_vpus_per_gb = 10
  }
  metadata = {
    ssh_authorized_keys = trimspace(var.ssh_public_key)
    user_data           = filebase64("${path.module}/bootstrap.sh")
  }
  instance_options {
    are_legacy_imds_endpoints_disabled = true
  }
  lifecycle {
    prevent_destroy = true
    ignore_changes  = [source_details[0].source_id]
  }
}

output "server_ip" {
  value = oci_core_instance.host.public_ip
}
