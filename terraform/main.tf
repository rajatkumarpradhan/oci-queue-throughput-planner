terraform {
  required_version = ">= 1.9.0"
  required_providers {
    oci = {
      source  = "oracle/oci"
      version = ">= 6.0.0"
    }
  }
}

provider "oci" {
  tenancy_ocid = var.tenancy_ocid
  region       = var.region
}

variable "tenancy_ocid" {
  description = "Tenancy OCID. Only needed for a real plan or apply."
  type        = string

  validation {
    condition     = startswith(var.tenancy_ocid, "ocid1.tenancy.")
    error_message = "the tenancy OCID must start with ocid1.tenancy."
  }
}

variable "region" {
  description = "Region identifier, for example ap-mumbai-1."
  type        = string
}

variable "compartment_id" {
  description = "Compartment for the queue."
  type        = string

  validation {
    condition     = startswith(var.compartment_id, "ocid1.")
    error_message = "the compartment id must look like an OCID."
  }
}

variable "queue_name" {
  description = "Display name of the queue."
  type        = string
  default     = "order-events"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,40}$", var.queue_name))
    error_message = "the queue name is lower case letters, digits and dashes."
  }
}

variable "visibility_seconds" {
  description = "How long a message stays hidden while a consumer works on it."
  type        = number
  default     = 30

  validation {
    condition     = var.visibility_seconds >= 10 && var.visibility_seconds <= 43200
    error_message = "visibility is between 10 seconds and 12 hours."
  }
}

variable "retention_seconds" {
  description = "How long a message is kept before it expires."
  type        = number
  default     = 345600

  validation {
    condition     = var.retention_seconds >= 60 && var.retention_seconds <= 604800
    error_message = "retention is between one minute and seven days."
  }
}

variable "timeout_seconds" {
  description = "How long a single receive call may wait for a message."
  type        = number
  default     = 20

  validation {
    condition     = var.timeout_seconds > 0 && var.timeout_seconds <= 30
    error_message = "a receive timeout is between 1 and 30 seconds."
  }
}

variable "dead_letter_after" {
  description = "Deliveries before a message moves to the dead letter queue. Zero disables it."
  type        = number
  default     = 5

  validation {
    condition     = var.dead_letter_after >= 0 && var.dead_letter_after <= 20
    error_message = "the dead letter threshold is between 0 and 20 deliveries."
  }
}

# The visibility timeout is the setting that decides whether two consumers
# work on the same message, so it is tied to the batch time the planner
# reports rather than left at whatever the console offered.
resource "oci_queue_queue" "this" {
  compartment_id                   = var.compartment_id
  display_name                     = var.queue_name
  visibility_in_seconds            = var.visibility_seconds
  retention_in_seconds             = var.retention_seconds
  timeout_in_seconds               = var.timeout_seconds
  dead_letter_queue_delivery_count = var.dead_letter_after

  freeform_tags = {
    managed_by = "queue-throughput-planner"
  }
}

output "queue_id" {
  description = "OCID of the queue."
  value       = oci_queue_queue.this.id
}

output "messages_endpoint" {
  description = "Endpoint producers and consumers use."
  value       = oci_queue_queue.this.messages_endpoint
}

output "visibility_seconds" {
  description = "Visibility timeout in force."
  value       = var.visibility_seconds
}

output "dead_letter_enabled" {
  description = "Whether a message is moved aside after repeated failures."
  value       = var.dead_letter_after > 0
}
