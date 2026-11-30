# Architecture

The command parses the attempt count and calls the pure policy. The policy
has no network clients or storage. The architecture gate protects that boundary.
