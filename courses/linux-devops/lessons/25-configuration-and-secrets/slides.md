---
title: "Configuration and secrets"
subtitle: "Module 5: CI/CD and infrastructure as code"
---

<!-- layout: title -->
# Configuration and secrets
Same code everywhere, config from outside, secrets you can rotate.

???
This lesson separates what a process needs into code, config and secrets. We configure servers with Ansible, keep config in the environment, store secrets in a dedicated store, and rotate credentials without downtime.

---

<!-- layout: numbers -->
# One password, three mistakes
- **14** services share one database password
- **3 years** in Git, cloned by **40** people
- **1 weekend** planned to change it

???
The password was baked into code, stored like ordinary config and never designed to change. Rotating it meant redeploying fourteen services at the same instant. Each of those mistakes has a standard fix.

---

<!-- layout: diagram -->
# Code, config, secrets
```mermaid
flowchart LR
    IMG["image: code"] --> P["process"]
    CFG["config per env"] --> P
    SS["secret store"] --> P
    SS --> AUD["audit log"]
    ROT["rotation"] --> SS
```
Secrets travel a separate path with audit and rotation.

???
The image is identical everywhere. Config changes per environment. Secrets are the part of config that grants access, so they come from a store that controls who reads them, logs every read and can rotate them.

---

<!-- layout: bullets -->
# Config in the environment
- Twelve-Factor: store config in the **environment**
- Same artifact, different env vars per deploy
- Test: could you open-source the code without leaking anything?
- Validate every value at startup; exit with a clear message

???
Environment variables are set by whatever starts the process, so the artifact never changes. Read them once at startup, check types and required fields, and refuse to start if something is wrong. A startup failure is much better than a failure on the first request at three in the morning.

---

<!-- layout: code -->
# Fail fast on bad config
```python
errors = []
if not env.get("DATABASE_URL"):
    errors.append("DATABASE_URL is required")
try:
    port = int(env.get("PORT", "8000"))
except ValueError:
    errors.append("PORT must be an integer")
if errors:
    sys.exit("config error: " + "; ".join(errors))
```

???
This collects every problem and reports them together, so the operator fixes them in one pass. The full version in the article returns a frozen config object. After this point, the rest of the app never reads the environment directly.

---

<!-- layout: section -->
# Configuring servers
Describe the machine's state; let the tool converge it.

???
Infrastructure as code created the servers. Configuration management decides what is on them: packages, files, users and services. Ansible is our example; Chef, Puppet and Salt solve the same problem.

---

<!-- layout: diagram -->
# Ansible pushes over SSH
```mermaid
flowchart LR
    CN["control node"] -->|"SSH"| W1["web1"]
    CN -->|"SSH"| W2["web2"]
    W1 --> R["ok or changed"]
    W2 --> R
```
Agentless: only SSH and Python on the hosts.

???
You run a playbook from a control node, often a CI runner. It connects to each host in the inventory, runs modules, and each task reports ok if nothing needed changing or changed if it acted. A second run should report zero changes.

---

<!-- layout: code -->
# A playbook task and its handler
```yaml
- name: Write the site config from a template
  ansible.builtin.template:
    src: templates/shop.conf.j2
    dest: /etc/nginx/sites-available/shop.conf
    mode: "0644"
  notify: Reload nginx
# under handlers:
- name: Reload nginx
  ansible.builtin.service:
    name: nginx
    state: reloaded
```

???
The template task writes the file only if its content differs. Only then does it notify the handler, which reloads nginx once at the end of the play. Run with check and diff first to see what would change.

---

<!-- layout: compare -->
# Configure in place or bake images?
## Configure in place
- Run Ansible regularly on long-lived hosts
- Easy to adopt on an existing fleet
- Drift between runs
## Immutable images
- Bake everything in CI, replace servers
- No drift inside servers
- Rebuild for every change

???
Containers push applications towards immutable images. Configuration management stays common for hosts themselves, databases on virtual machines, and for building the images. Many teams use both.

---

<!-- layout: bullets -->
# What a secret store gives you
- Encryption at rest
- Access by **service identity**, scoped per service
- An audit log of every read
- Versions, so two can be valid at once
- **Dynamic secrets** with leases that expire

???
Vault and the cloud secret managers share these features. The key shift is identity: a service proves who it is with its platform identity rather than a shared master password, and a policy decides what it may read.

---

<!-- layout: anim -->
# Dynamic database credentials

```anim
{
  "type": "sequence",
  "title": "A dynamic credential",
  "participants": ["App", "Secret store", "Database"],
  "messages": [
    { "from": "App", "to": "Secret store", "label": "log in with identity", "caption": "The app proves who it is." },
    { "from": "App", "to": "Secret store", "label": "read database/creds/orders", "caption": "It asks for database credentials." },
    { "from": "Secret store", "to": "Database", "label": "CREATE ROLE v-orders-x7k2", "caption": "The store creates a new user." },
    { "from": "Secret store", "to": "App", "label": "user, password, lease 1h", "caption": "The app gets a one-hour credential." },
    { "from": "Secret store", "to": "Database", "label": "DROP ROLE when lease ends", "caption": "Unrenewed credentials are revoked." }
  ]
}
```

???
The app logs in with its identity and asks for database credentials for its role. The store creates a brand new database user and returns it with a one-hour lease. If the app does not renew, the store drops the user. A leaked credential is useless within the hour, and logs show exactly which instance did what.

---

<!-- layout: anim -->
# Rotation with two credentials

```anim
{
  "type": "table",
  "title": "Dual-credential rotation",
  "columns": ["Step", "A", "B", "Apps use"],
  "frames": [
    { "rows": [["0", "valid", "-", "A"]], "caption": "Apps use A." },
    { "rows": [["0", "valid", "-", "A"], ["1", "valid", "created", "A"]], "caption": "Create B; both work." },
    { "rows": [["0", "valid", "-", "A"], ["1", "valid", "created", "A"], ["2", "valid", "current", "A and B"]], "caption": "Mark B current; apps switch as they refresh." },
    { "rows": [["0", "valid", "-", "A"], ["1", "valid", "created", "A"], ["2", "valid", "current", "A and B"], ["3", "revoked", "current", "B"]], "highlight": [[3, 1]], "caption": "Logs show no use of A, so revoke it." }
  ]
}
```

???
Never change a password in place while clients use it. Create a second valid credential, mark it current, and let each app move over on its own refresh. Only when logs show nobody uses the old one do you revoke it.

---

<!-- layout: bullets -->
# Rotation checklist
- Apps must **re-read** secrets: on a timer or on auth failure
- Overlap longer than the refresh interval, with margin
- Rotate on a schedule **and** after any suspected leak
- Prefer short-lived credentials: dynamic secrets, OIDC

???
An app that reads its password once at boot cannot rotate without a restart. If apps refresh every ten minutes, keep the old credential for at least twenty. Short-lived credentials make rotation continuous instead of an event.

---

<!-- layout: statement -->
# A leaked secret is compromised, even if you delete it
Revoke first, check the audit log, then clean up.

???
Clones, forks, caches and chat history keep the value. So the first step is always to rotate and revoke. Then look for any use of the leaked credential, and only then fix history and the process that let it leak.

---

<!-- layout: numbers -->
# Worked example: no more weekend
- **14** services get **14** separate users
- **5 min** secret file refresh, **20 min** rotation overlap
- **30 days** maximum life of any password
- **0** restarts needed per rotation

???
Each service gets its own user and secret, read from a refreshed file. The old shared user is watched until nobody logs in with it, including a nightly job found on day two, then revoked. Rotation becomes an automated thirty-minute job every thirty days.

---

<!-- layout: quiz -->
# Apps refresh secrets every 15 minutes. Old credential revoked 5 minutes after the switch. Result?
- Nothing, apps switch instantly
- Some apps fail to connect until their next refresh (correct)
- The secret store rejects the rotation
- The database restarts

???
Apps that refreshed just before the switch still hold the old password for up to fifteen minutes. Revoking after five minutes breaks their new connections. The overlap must exceed the refresh interval, and revocation should wait for zero use in the logs.

---

<!-- layout: recap -->
# Recap
- Code in the image; config from the environment; secrets from a store
- Validate config at startup and fail fast
- Ansible: idempotent tasks, handlers, `--check --diff` first
- Secret stores: identity, audit, versions, dynamic leases
- Rotate with two valid credentials; revoke after zero use

???
That completes the automation module: Git workflows, CI, deployment strategies, infrastructure as code and now config and secrets. Next module we run all of this in production on Kubernetes and watch it with monitoring.
