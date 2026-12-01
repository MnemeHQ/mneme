resource "aws_security_group" "inline_public_ssh" {
  name        = "inline-public-ssh"
  description = "unsupported inline rule representation"
  vpc_id      = "vpc-0123456789abcdef0"

  ingress {
    description = "public SSH"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress = []
}
