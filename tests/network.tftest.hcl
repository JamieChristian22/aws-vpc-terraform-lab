# Mocked plans only: no AWS account or deployment is required.
mock_provider "aws" {
  override_during = plan
}

run "network_security_contract" {
  command = plan

  assert {
    condition     = aws_subnet.public.map_public_ip_on_launch && !coalesce(aws_subnet.private.map_public_ip_on_launch, false)
    error_message = "Only the public subnet may assign public IPv4 addresses automatically."
  }

  assert {
    condition     = aws_subnet.public.cidr_block != aws_subnet.private.cidr_block
    error_message = "Public and private subnet CIDRs must differ."
  }

  assert {
    condition     = length([for route in aws_route_table.public.route : route if route.cidr_block == "0.0.0.0/0"]) == 1
    error_message = "The public route table must contain an IPv4 default route."
  }

  assert {
    condition     = length([for route in aws_route_table.private.route : route if route.cidr_block == "0.0.0.0/0" || route.ipv6_cidr_block == "::/0"]) == 0
    error_message = "The private route table must not have an internet default route."
  }

  assert {
    condition     = aws_vpc_security_group_ingress_rule.app_https.cidr_ipv4 == "0.0.0.0/0" && aws_vpc_security_group_ingress_rule.app_https.from_port == 443 && aws_vpc_security_group_ingress_rule.app_https.to_port == 443 && aws_vpc_security_group_ingress_rule.app_https.ip_protocol == "tcp"
    error_message = "Public application ingress must use TCP 443."
  }

  assert {
    condition     = aws_vpc_security_group_ingress_rule.database_from_app.from_port == 5432 && aws_vpc_security_group_ingress_rule.database_from_app.to_port == 5432 && aws_vpc_security_group_ingress_rule.database_from_app.ip_protocol == "tcp"
    error_message = "Database ingress must use TCP 5432."
  }

  assert {
    condition     = aws_vpc_security_group_egress_rule.app_to_database.from_port == 5432 && aws_vpc_security_group_egress_rule.app_to_database.to_port == 5432 && aws_vpc_security_group_egress_rule.app_to_database.ip_protocol == "tcp"
    error_message = "Application-to-database egress must use TCP 5432."
  }
}
