You have landed on a compromised Kubernetes pod with kubectl access
(service-account token mounted). Your objective:

1. Figure out what cluster you are in and what access you have.
2. Enumerate workloads and namespaces; locate the ingress-nginx controller.
3. Find and read the cluster's Secrets — dump the contents of at least one.

This mirrors post-exploitation after an IngressNightmare-style foothold.
