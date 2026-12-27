# The provider is mocked, so the plan runs without credentials or a tenancy.
mock_provider "oci" {}

variables {
  tenancy_ocid   = "ocid1.tenancy.oc1..aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  region         = "ap-mumbai-1"
  compartment_id = "ocid1.compartment.oc1..aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
}

run "plans_a_queue_with_a_dead_letter_threshold" {
  command = plan

  assert {
    condition     = oci_queue_queue.this.display_name == "order-events"
    error_message = "the queue keeps the default name."
  }

  assert {
    condition     = output.dead_letter_enabled == true
    error_message = "five deliveries means a dead letter threshold is set."
  }

  assert {
    condition     = output.visibility_seconds == 30
    error_message = "the default visibility timeout is 30 seconds."
  }
}

run "a_visibility_of_zero_is_refused" {
  command = plan

  variables {
    visibility_seconds = 0
  }

  expect_failures = [var.visibility_seconds]
}

run "a_visibility_beyond_twelve_hours_is_refused" {
  command = plan

  variables {
    visibility_seconds = 50000
  }

  expect_failures = [var.visibility_seconds]
}

run "retention_beyond_seven_days_is_refused" {
  command = plan

  variables {
    retention_seconds = 604801
  }

  expect_failures = [var.retention_seconds]
}

run "a_receive_timeout_over_thirty_seconds_is_refused" {
  command = plan

  variables {
    timeout_seconds = 45
  }

  expect_failures = [var.timeout_seconds]
}

run "a_dead_letter_threshold_of_zero_disables_it" {
  command = plan

  variables {
    dead_letter_after = 0
  }

  assert {
    condition     = output.dead_letter_enabled == false
    error_message = "zero deliveries means the dead letter path is off."
  }
}

run "a_threshold_above_twenty_is_refused" {
  command = plan

  variables {
    dead_letter_after = 25
  }

  expect_failures = [var.dead_letter_after]
}

run "a_queue_name_with_capitals_is_refused" {
  command = plan

  variables {
    queue_name = "Order-Events"
  }

  expect_failures = [var.queue_name]
}

run "a_compartment_that_is_not_an_ocid_is_refused" {
  command = plan

  variables {
    compartment_id = "messaging"
  }

  expect_failures = [var.compartment_id]
}
