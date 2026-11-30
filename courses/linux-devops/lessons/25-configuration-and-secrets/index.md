---
title: "Configuration and secrets"
slug: "25-configuration-and-secrets"
number: 25
module: "automation"
summary: "Configuration management with Ansible, config in the environment, secret stores, and rotating credentials without downtime."
objectives:
  - "Separate config from code and validate it at startup"
  - "Configure servers idempotently with a configuration management tool"
  - "Store and inject secrets safely, and rotate credentials without downtime"
prerequisites: ["24-infrastructure-as-code"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "The Twelve-Factor App: III. Config"
    url: "https://12factor.net/config"
  - title: "Ansible documentation"
    url: "https://docs.ansible.com/"
  - title: "HashiCorp Vault documentation"
    url: "https://developer.hashicorp.com/vault/docs"
  - title: "AWS Secrets Manager: Rotate secrets"
    url: "https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotating-secrets.html"
  - title: "GitHub Docs: About secret scanning"
    url: "https://docs.github.com/en/code-security/concepts/secret-security/secret-scanning"
---

## Why this matters

A company has 14 services that talk to one PostgreSQL database. All 14 use the same database user and password. The password sits in a `config.py` file committed to Git three years ago. Since then, 40 people have cloned the repository, including contractors who have left.

A security review asks the team to change the password. They discover that every service reads it at startup from that file. Changing it means editing the file, rebuilding 14 images, and redeploying all 14 services at the exact moment the database password changes. Any service that restarts a minute early or late fails every query. The team schedules a weekend for it, and the old password still lives in Git history forever.

Three separate mistakes caused this: config was baked into code, a secret was stored like ordinary config, and nobody designed for rotation. This lesson fixes all three. You will keep config in the environment, configure servers with an idempotent tool, put secrets in a dedicated store, and rotate them without downtime.

## Mental model

Split everything a running process needs into three layers:

- **Code:** identical in every environment. Built once (lesson 22).
- **Config:** everything that varies between deploys: hostnames, ports, feature flags, log levels.
- **Secrets:** the subset of config that grants access: passwords, API keys, private keys, tokens.

```mermaid
flowchart LR
    IMG["image: code, same everywhere"] --> PROC["running process"]
    CFG["config: per environment"] --> PROC
    SS["secret store"] -->|"fetched at start or mounted"| PROC
    SS --> AUD["audit log: who read what, when"]
    ROT["rotation job"] --> SS
```

Notice that secrets arrive from a separate path with its own audit log and its own rotation. Config can sit in a plain file or environment variable that many people can read. Secrets cannot: they need access control, an audit trail and a way to change them without redeploying code.

A useful test from the Twelve-Factor App: could you open-source your code today without leaking a credential? If not, config or secrets are mixed into the code.

## Config from the environment

The Twelve-Factor App's third factor says to store config in the environment. In practice that means environment variables, set by whatever starts the process: a systemd unit (lesson 7), a Compose file (lesson 19), a container orchestrator, or a CI job.

Why environment variables:

- They are set per deploy without changing the artifact.
- Every language and platform can read them.
- They do not end up in Git by accident the way config files do.

A good app treats config as an input that must be valid. It reads every value once at startup, checks types and required fields, and refuses to start with a clear message if anything is wrong. Failing at startup is far better than failing on the first request that needs the missing value at 3 a.m.

```python
import os
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    database_url: str
    port: int
    log_level: str


def load_config(env: dict[str, str]) -> Config:
    """Read config from environment variables and fail fast if any is wrong."""
    errors = []
    database_url = env.get("DATABASE_URL", "")
    if not database_url:
        errors.append("DATABASE_URL is required")
    try:
        port = int(env.get("PORT", "8000"))
    except ValueError:
        errors.append("PORT must be an integer")
        port = 0
    log_level = env.get("LOG_LEVEL", "info").lower()
    if log_level not in {"debug", "info", "warning", "error"}:
        errors.append("LOG_LEVEL must be debug, info, warning or error")
    if errors:
        sys.exit("config error: " + "; ".join(errors))
    return Config(database_url, port, log_level)


if __name__ == "__main__":
    cfg = load_config(dict(os.environ))
    print(f"listening on port {cfg.port}, log level {cfg.log_level}")
```

Running it with `PORT=abc` and no `DATABASE_URL` exits with `config error: DATABASE_URL is required; PORT must be an integer`. All the problems appear at once, so the operator fixes them in one pass.

### Where each kind of value belongs

| Value | Example | Where it lives |
|---|---|---|
| Constant for all deploys | Max upload size the code supports | In code |
| Per-environment setting | `LOG_LEVEL=debug` in staging | Environment variable or config file per env |
| Shared settings for many services | Internal service URLs | Config repo or config service, injected as env |
| Secret | Database password, API key | Secret store, injected at start or fetched at runtime |
| Feature switch | `new_checkout` on for 5% | Feature flag service (lesson 23) |

Environment variables have limits. Every process the app starts inherits them, crash reporters may dump them, and anyone who can inspect the process can read them. For secrets, a file mounted with tight permissions or a direct fetch from the secret store is often safer. More on that below.

## Configuring servers with Ansible

Lesson 24 created infrastructure: networks, servers, buckets. Something still has to configure what runs on a server: packages, users, files, services. Doing that by hand over SSH on 20 servers gives you 20 slightly different servers. **Configuration management** tools describe the desired state of a machine and enforce it. Ansible is the worked example here; Chef, Puppet and Salt solve the same problem.

Ansible's model:

- **Control node:** the machine you run Ansible from, such as a laptop or a CI runner.
- **Inventory:** a list of managed hosts, grouped, for example `web` and `db`.
- **Playbook:** a YAML file listing **plays**; each play targets a group and runs **tasks** in order.
- **Module:** the unit of work a task calls, such as installing a package or writing a file. Modules check current state first and change only what differs.
- **Agentless:** Ansible connects over SSH and runs modules with Python on the host. Nothing needs to be installed and running on the host besides SSH and Python.

```mermaid
flowchart LR
    CN["control node: playbook and inventory"] -->|"SSH"| W1["web1"]
    CN -->|"SSH"| W2["web2"]
    CN -->|"SSH"| W3["web3"]
    W1 --> R1["report: ok or changed"]
    W2 --> R1
    W3 --> R1
```

Notice that each host reports per task whether it was already correct ("ok") or had to be changed ("changed"). Running the same playbook again should report zero changes.

An inventory and a playbook:

```ini
[web]
web1.example.internal
web2.example.internal

[web:vars]
ansible_user=deploy
```

```yaml
- name: Configure web servers
  hosts: web
  become: true
  vars:
    app_port: 8000
  tasks:
    - name: Install nginx
      ansible.builtin.apt:
        name: nginx
        state: present
        update_cache: true

    - name: Write the site config from a template
      ansible.builtin.template:
        src: templates/shop.conf.j2
        dest: /etc/nginx/sites-available/shop.conf
        mode: "0644"
      notify: Reload nginx

    - name: Enable the site
      ansible.builtin.file:
        src: /etc/nginx/sites-available/shop.conf
        dest: /etc/nginx/sites-enabled/shop.conf
        state: link
      notify: Reload nginx

    - name: Make sure nginx is running and starts at boot
      ansible.builtin.service:
        name: nginx
        state: started
        enabled: true

  handlers:
    - name: Reload nginx
      ansible.builtin.service:
        name: nginx
        state: reloaded
```

Things to notice:

- Tasks say `state: present`, `state: started`, `state: link`. They describe an end state, like Terraform, not a command.
- The template task fills a Jinja2 template with variables such as `app_port`, so one template serves every environment.
- `notify` triggers a **handler** only if the task changed something. Nginx reloads once at the end of the play, and only when its config actually changed.
- Module names are fully qualified, such as `ansible.builtin.apt`, which avoids clashes with modules from other collections.

Run it in **check mode** first: `ansible-playbook -i inventory.ini site.yml --check --diff`. Check mode reports what would change without changing it, and `--diff` shows file differences. It is Ansible's equivalent of a plan, with one caveat: tasks that depend on earlier changes may not predict accurately.

### Secrets in Ansible

Playbooks often need a secret, such as a database password for a config file. **Ansible Vault** encrypts variable files with a password so they can be committed: `ansible-vault encrypt group_vars/web/vault.yml`, then run with `--ask-vault-pass` or a vault password file. That is better than plain text, but every person with the vault password can read every secret in it, and rotating means re-encrypting and redeploying. Many teams instead have Ansible look up secrets from a central secret store at run time.

### Configuration management or immutable images?

There are two ways to keep servers consistent:

- **Mutable, configured in place:** start from a base server and run Ansible regularly to converge it. Works well for long-lived servers and is easy to adopt.
- **Immutable images:** bake everything into a machine or container image in CI, and replace servers instead of changing them. No drift inside servers, because nobody changes them.

Containers (module 4) push most teams towards immutable images for applications. Configuration management remains common for the hosts themselves, for databases on virtual machines, and for building the images.

## Secret stores

A **secret store** is a service built to hold secrets. Examples include HashiCorp Vault and the managed secret services of each cloud provider, such as AWS Secrets Manager, Google Cloud Secret Manager and Azure Key Vault. They differ in detail but share core features:

- **Encryption at rest** with keys the store manages, often backed by a hardware security module or a cloud key service.
- **Access by identity.** A service proves who it is with its cloud role, Kubernetes service account or another identity, and a policy says which secrets that identity may read. No shared master password.
- **Audit log** of every read and write.
- **Versions**, so a rotation can be rolled back and two versions can be valid at once.
- **Dynamic secrets** (Vault and some others): instead of storing a password, the store creates a fresh credential on request, with a **lease** after which it is revoked automatically.

### Getting secrets into the process

| Method | How | Watch out for |
|---|---|---|
| Environment variable at start | The platform reads the store and sets `DB_PASSWORD` before starting the app | Visible to child processes and process inspection; change needs a restart |
| Mounted file | An agent or the orchestrator writes the secret to a file with mode `0400` | File must be on a memory-backed filesystem; app must re-read on change |
| Fetch from the app | The app calls the store's API at startup and on refresh | Store becomes a runtime dependency; cache and handle outages |

Whichever method you use, the app's identity is what unlocks the secret. In a CI pipeline that identity comes from OIDC (lesson 22); on a cloud server, from the instance role; in Kubernetes, from the service account.

### Dynamic database credentials

With static secrets, 14 services share one password that lives for years. With dynamic secrets, each instance gets its own short-lived credential:

```anim
{
  "type": "sequence",
  "title": "An app gets a dynamic database credential",
  "participants": ["App", "Secret store", "Database"],
  "messages": [
    { "from": "App", "to": "Secret store", "label": "log in with service identity", "caption": "The app proves who it is with its platform identity, not a password." },
    { "from": "Secret store", "to": "App", "label": "token, policy: orders-app", "caption": "The store checks the identity and returns a token scoped to one policy." },
    { "from": "App", "to": "Secret store", "label": "read database/creds/orders", "caption": "The app asks for database credentials for its role." },
    { "from": "Secret store", "to": "Database", "label": "CREATE ROLE v-orders-x7k2", "caption": "The store creates a new database user with limited grants." },
    { "from": "Secret store", "to": "App", "label": "user, password, lease 1h", "caption": "The app receives a unique user and password valid for one hour." },
    { "from": "App", "to": "Database", "label": "connect as v-orders-x7k2", "caption": "The app connects with credentials no other instance shares." },
    { "from": "Secret store", "to": "Database", "label": "DROP ROLE when lease ends", "caption": "If the app does not renew, the store revokes the user automatically." }
  ]
}
```

Notice two properties. A leaked credential expires within the lease, so the window of exposure is an hour, not years. And the database logs name the instance, so you can trace which instance ran a bad query. The cost: the secret store is now on the startup path, so it must be highly available, and the app must renew leases or reconnect with new credentials.

## Rotation

**Rotation** means replacing a secret with a new one on a schedule or after a suspected leak. Short lifetimes limit the damage of an undetected leak. The hard part is doing it without downtime.

### The dual-credential pattern

Never change a secret in place while clients use it. Instead, make two credentials valid at the same time for a short overlap:

```anim
{
  "type": "table",
  "title": "Rotating a database password with two users",
  "columns": ["Step", "Credential A", "Credential B", "Apps use"],
  "frames": [
    { "rows": [["0", "valid", "-", "A"]], "caption": "All apps use credential A." },
    { "rows": [["0", "valid", "-", "A"], ["1", "valid", "created", "A"]], "highlight": [[1, 2]], "caption": "Create credential B with the same grants. Both work now." },
    { "rows": [["0", "valid", "-", "A"], ["1", "valid", "created", "A"], ["2", "valid", "current", "A and B"]], "highlight": [[2, 2]], "caption": "Mark B as current in the store; apps pick it up as they refresh or restart." },
    { "rows": [["0", "valid", "-", "A"], ["1", "valid", "created", "A"], ["2", "valid", "current", "A and B"], ["3", "unused", "current", "B"]], "highlight": [[3, 1]], "caption": "Database logs show no logins with A for a full refresh period." },
    { "rows": [["0", "valid", "-", "A"], ["1", "valid", "created", "A"], ["2", "valid", "current", "A and B"], ["3", "unused", "current", "B"], ["4", "revoked", "current", "B"]], "highlight": [[4, 1]], "caption": "Revoke A. The next rotation creates a new credential and repeats." }
  ]
}
```

Notice that no step requires every app to switch at the same instant. Each app moves from A to B in its own time during step 2, and A is only revoked once evidence shows nobody uses it.

Managed secret services build this in. AWS Secrets Manager, for example, rotates through a function that creates the new secret as a pending version, sets it on the database, tests it and then marks it current, keeping the previous version labelled for rollback. The details differ by service, so read your store's rotation docs.

### Rotation checklist

- **Apps must reload.** Either re-read the secret on a timer, re-read on authentication failure, or restart in a rolling fashion. An app that reads its password once at boot and caches it forever cannot rotate without a restart.
- **Overlap long enough.** The overlap must exceed the longest refresh interval. If apps refresh every 10 minutes, keep A valid for at least 20 to be safe.
- **Rotate on a schedule and on demand.** A schedule (for example every 30 to 90 days for static secrets) keeps the process exercised. A suspected leak triggers an immediate rotation.
- **Prefer short-lived credentials.** Dynamic secrets and OIDC tokens make rotation automatic and continuous.

### When a secret leaks

If a secret is committed to Git, pasted in chat or printed in a log, assume it is compromised. Removing the commit does not help: clones, forks and caches keep it.

```mermaid
flowchart LR
    L["leak found"] --> N["create replacement"]
    N --> SW["switch clients"]
    SW --> RV["revoke leaked secret"]
    RV --> AU["check audit logs since the leak"]
    AU --> FX["clean history, fix the process"]
```

Notice that cleaning Git history comes last. It reduces future exposure but does nothing about copies already taken.

1. **Revoke or rotate it first.** Create the replacement, switch clients, revoke the leaked one.
2. **Check the audit logs** for use of the leaked credential since the leak.
3. **Then clean up** history if needed, and fix the process that let it leak.

Secret scanning tools catch many leaks before or just after they happen. GitHub, for example, scans pushes for known secret formats and can block a push that contains one. Pre-commit hooks can do the same on developer machines.

## Worked example

The company from the opening has 14 services, about 60 instances in total, sharing one database password stored in Git. Plan the move to a secret store and the first rotation without downtime. Timings are illustrative.

**Step 1: assume the current password is compromised.** It has been in Git for three years and 40 people have cloned the repo. It must be rotated, not just moved.

**Step 2: give each service its own database user.** Create 14 users with only the grants each service needs. This alone shrinks the damage from any future leak from "everything" to one service's tables.

**Step 3: store the new credentials in the secret store.** One secret per service, readable only by that service's identity. Add audit logging.

**Step 4: change how services read the secret.** Each service reads its password from a mounted file that a sidecar agent refreshes every 5 minutes, and it re-reads the file when the database rejects a login. Deploy this change with a normal canary rollout (lesson 23). Because the new users exist and the old shared user still works, each service can switch whenever its deploy reaches it.

**Step 5: watch for the old user.** Query the database's connection log for logins by the old shared user. After all 14 services are deployed, logins should fall to zero. Wait a full day to catch batch jobs and cron tasks that run rarely. In this example, one nightly report job still uses the old user; it is found on day 2 and moved.

**Step 6: revoke the old user.** Change its password to a random value, then drop it a week later. Remove the password from the code. It stays in Git history, but it no longer works.

**Step 7: set up regular rotation.** Each service's password rotates every 30 days with the dual-credential pattern: the store creates a second user for that service, marks it current, waits 20 minutes (twice the 5-minute refresh plus margin, rounded up), confirms no logins with the old one, and revokes it. Time per rotation: about 30 minutes, fully automated, no restarts.

Result: the weekend outage plan becomes a background job, and a future leak exposes one service's data for at most 30 days instead of everything forever. Moving to dynamic credentials with 1-hour leases would shrink that window further.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Env vars from the platform | Simple, universal | Visible to child processes; restart to change | Non-secret config; low-risk secrets |
| Mounted secret files | Not inherited; can refresh in place | App must re-read; needs agent or orchestrator | Most secrets in containers |
| App fetches from store | Full control, fast rotation | Store becomes a runtime dependency | Apps that need frequent rotation |
| Ansible Vault files | Secrets in Git, encrypted | Shared password; manual rotation | Small teams, few secrets |
| Dynamic secrets | Short-lived, per-instance, audited | Store must be highly available; renewal logic | Databases and clouds the store supports |
| Configure in place | Easy to adopt; handles long-lived hosts | Drift between runs | Existing server fleets |
| Immutable images | No drift; easy rollback | Rebuild for every change | Containers and autoscaled fleets |

Failure modes to plan for:

- **Secret store outage.** Apps that fetch at startup cannot start. Cache the current secret, run the store highly available, and test what happens when it is down.
- **Rotation without reload.** The old credential is revoked while an app still caches it. Verify zero use before revoking.
- **Over-broad access.** One identity reads every secret, so one compromised service exposes all. Scope policies per service.
- **Secrets in logs and crash dumps.** An error handler prints the environment. Redact known secret fields, and avoid env vars for high-value secrets.

## Common mistakes

- **Committing secrets "just for now":** Git keeps them forever and clones spread them. Use a store from day one, and add secret scanning.
- **One credential shared by every service:** a leak anywhere exposes everything and rotation needs a coordinated restart. Give each service its own.
- **Changing a password in place:** every client fails until it picks up the new value. Use two valid credentials and overlap.
- **Treating base64 as encryption:** encoded secrets, such as plain Kubernetes Secret manifests, are readable by anyone with the file. Encrypt at rest and restrict access.
- **Running Ansible without check mode in production:** surprises land on every host at once. Run `--check --diff` first, and roll out to one host group before the rest.
- **Validating config lazily:** a missing value surfaces on the first request that needs it, hours later. Validate everything at startup and exit with a clear message.

## In an interview

You may be asked "How do you manage secrets for 50 microservices?" or "A database password was committed to a public repo. What do you do?"

A strong answer separates code, config and secrets. Config comes from the environment and is validated at startup. Secrets live in a store, accessed by service identity with per-service policies and audit logs, injected as files or fetched at runtime. Rotation uses overlapping credentials or, better, short-lived dynamic credentials. For a leak, revoke first, check audit logs, then clean up. Configuration management tools such as Ansible keep hosts consistent, or images are baked immutably.

Likely follow-ups:

- **"Why not just use environment variables for secrets?"** They are fine for many cases, but they are inherited by child processes and appear in debug dumps. Files or direct fetches limit exposure and allow refresh without restart.
- **"How do you rotate without downtime?"** Create a second valid credential, switch clients gradually, confirm the old one is unused, then revoke it.
- **"What if the secret store is down?"** Running apps keep their cached credentials; new instances cannot start. Run the store highly available and alert on it like any critical dependency.

## Practice

1. Apps refresh their database password from a mounted file every 15 minutes. Your rotation job creates the new credential, marks it current and revokes the old one 5 minutes later. What happens, and what should the overlap be?

> [!TIP]
> **Answer:** Apps that have not refreshed in the last 5 minutes still use the old password when it is revoked, so their new connections fail until their next refresh, up to 10 more minutes. The overlap must exceed the 15-minute refresh interval with margin, for example 30 minutes, and the job should check logs for zero use before revoking.

2. A playbook task runs `ansible.builtin.command: systemctl restart nginx` on every run. What is wrong, and what should it be?

> [!TIP]
> **Answer:** A raw command always reports "changed" and restarts nginx on every run, even when nothing changed, which breaks idempotency and drops connections. Move the restart into a handler, use `ansible.builtin.service` with `state: reloaded`, and trigger it with `notify` only from tasks that change the config.

3. A developer pastes a production API key into a public chat channel and deletes the message 2 minutes later. List your next three steps in order.

> [!TIP]
> **Answer:** First, rotate the key: issue a new one, switch clients and revoke the leaked one, because deletion does not undo exposure. Second, check the provider's audit logs for use of the leaked key since it was posted. Third, find out why a production key was within copy-paste reach and fix that, for example with per-developer scoped keys.

## Recap

- Split what a process needs into code, config and secrets; only code goes in the image.
- Keep config in the environment and validate all of it at startup.
- Configuration management tools such as Ansible describe host state and apply it idempotently over SSH; run check mode first.
- Secret stores give encryption, identity-based access, audit logs, versions and sometimes dynamic, short-lived credentials.
- Inject secrets as files or fetch them; be careful with env vars for high-value secrets.
- Rotate with two valid credentials and an overlap longer than the refresh interval; revoke only after zero use.
- When a secret leaks, revoke first, check audit logs, then clean up.

## Further reading

- [The Twelve-Factor App: Config](https://12factor.net/config): the case for strict separation of config from code.
- [Ansible documentation](https://docs.ansible.com/): inventories, playbooks, modules, handlers, check mode and Ansible Vault.
- [HashiCorp Vault documentation](https://developer.hashicorp.com/vault/docs): secrets engines, dynamic secrets, leases and auth methods.
- [AWS Secrets Manager: Rotate secrets](https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotating-secrets.html): one managed service's rotation flow and its staging labels.
- [GitHub Docs: About secret scanning](https://docs.github.com/en/code-security/concepts/secret-security/secret-scanning): finding and blocking committed secrets.
