resource "aws_eip" "old_vpn" {
  domain = "vpc"

  tags = {
    Name = "old-vpn"
  }
}

resource "aws_lb" "legacy_alb" {
  name               = "legacy-alb"
  load_balancer_type = "application"
  subnets            = [] # filled in per environment
}

resource "aws_nat_gateway" "legacy" {
  allocation_id = "eipalloc-0a1b2c3d4e5f60009" # sample
  subnet_id     = "subnet-0a1b2c3d4e5f60001"   # sample

  tags = {
    Name = "legacy-nat"
  }
}
