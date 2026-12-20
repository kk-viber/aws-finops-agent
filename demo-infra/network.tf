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
