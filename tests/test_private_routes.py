"""Check declared private routes in this root-module lab, not live AWS."""
import ipaddress
import re
import unittest
from pathlib import Path

import hcl2

ROOT = Path(__file__).resolve().parents[1]


def check_private_routes(documents):
    resources = {}
    for doc in documents:
        if doc.get("module"):
            raise ValueError("Module routes require explicit review")
        for block in doc.get("resource", []):
            for kind, names in block.items():
                for name, body in names.items():
                    key = (kind, name)
                    if key in resources or "count" in body or "for_each" in body:
                        raise ValueError(f"Unsupported resource expansion: {key}")
                    resources[key] = body

    def reference(value, kind):
        match = re.fullmatch(r"\$\{" + kind + r"\.([\w-]+)\.id\}", str(value))
        if not match or (kind, match[1]) not in resources:
            raise ValueError(f"Unresolved {kind} reference: {value}")
        return (kind, match[1])

    private = ("aws_subnet", "private")
    if private not in resources:
        raise ValueError("Private subnet missing")
    tables = []
    for (kind, name), body in resources.items():
        if kind == "aws_route_table_association" and "subnet_id" in body:
            if reference(body["subnet_id"], "aws_subnet") == private:
                tables.append(reference(body.get("route_table_id"), "aws_route_table"))
    if len(tables) != 1:
        raise ValueError("Expected exactly one private subnet route table association")
    table = resources[tables[0]]
    if "dynamic" in table:
        raise ValueError("Dynamic route blocks require explicit review")

    def check_route(route):
        if not isinstance(route, dict):
            raise ValueError("Unsupported route expression")
        for key in ("cidr_block", "ipv6_cidr_block", "destination_cidr_block",
                    "destination_ipv6_cidr_block"):
            if key in route:
                try:
                    network = ipaddress.ip_network(route[key], strict=False)
                except (ValueError, TypeError) as exc:
                    raise ValueError(f"Unresolved route destination: {route[key]}") from exc
                if network.prefixlen == 0:
                    raise ValueError(f"Private default route declared: {network}")

    inline = table.get("route", [])
    if not isinstance(inline, list):
        raise ValueError("Unsupported inline route expression")
    for route in inline:
        check_route(route)
    for (kind, name), body in resources.items():
        if kind == "aws_route" and reference(body.get("route_table_id"), "aws_route_table") == tables[0]:
            check_route(body)


def load_root():
    if list(ROOT.glob("*.tf.json")) or list(ROOT.glob("*override.tf")):
        raise ValueError("JSON or override configuration requires explicit review")
    return [hcl2.loads(path.read_text(encoding="utf-8")) for path in sorted(ROOT.glob("*.tf"))]


class PrivateRouteTests(unittest.TestCase):
    def test_declared_configuration(self):
        check_private_routes(load_root())

    def test_mutations(self):
        import copy
        for mutation in (
            'resource "aws_route" "bad" { route_table_id = aws_route_table.private.id destination_cidr_block = "0.0.0.0/0" }',
            'resource "aws_route" "bad" { route_table_id = aws_route_table.private.id destination_ipv6_cidr_block = "::/0" }',
            'resource "aws_route" "bad" { route_table_id = aws_route_table.private.id destination_cidr_block = var.unknown }',
        ):
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                check_private_routes(load_root() + [hcl2.loads(mutation)])
        docs = copy.deepcopy(load_root())
        for doc in docs:
            for block in doc.get("resource", []):
                if "aws_route_table" in block and "private" in block["aws_route_table"]:
                    block["aws_route_table"]["private"]["route"] = [{"cidr_block": "0.0.0.0/0"}]
        with self.assertRaisesRegex(ValueError, "Private default route"):
            check_private_routes(docs)


if __name__ == "__main__":
    unittest.main()
