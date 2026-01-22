# Rego Style Guide

> Source: [Open Policy Agent - Style Guide](https://www.openpolicyagent.org/docs/style-guide)

The purpose of this style guide is to provide a collection of recommendations and best practices for authoring Rego. From the maintainers of Open Policy Agent (OPA), and some of the most experienced members of the community, we hope to share lessons learnt from authoring and reviewing hundreds of thousands of lines of Rego over the years.

## Regal

Inspired by this style guide, [Regal](https://github.com/StyraInc/regal) is a linter for Rego that allows you to enforce many of the recommendations in this guide, as well as identifying issues, bugs and potential problems in your Rego policies.

---

## General Advice

### Optimize for Readability, Not Performance

Rego is a declarative language, which in the best case means you express **what** you want rather than **how** it should be retrieved. When authoring policy, do not try to be "smart" about assumed performance characteristics or optimizations. That's what OPA should worry about!

Optimize for **readability** and **obviousness**. Optimize for performance _only_ if you've identified performance issues in your policy, and even if you do — making your policy more compact or "clever" almost never helps at addressing the problem at hand.

### Use `opa fmt`

The `opa fmt` tool ensures consistent formatting across teams and projects. A good idea is to run `opa fmt --write` on save. To enforce formatting in your build pipeline, use `opa fmt --fail`.

**Tip**: `opa fmt` uses tabs for indentation. You can provide an `.editorconfig` file in your policy repository:

```editorconfig
[*.rego]
end_of_line = lf
insert_final_newline = true
charset = utf-8
indent_style = tab
indent_size = 4
```

### Use Strict Mode

Strict mode provides extra checks for common mistakes like redundant imports or unused variables. Include this step as part of your build pipeline:

```bash
opa check --strict path/to/policies
```

### Use Metadata Annotations

Favor metadata annotations over regular comments. Metadata annotations allow external tools and editors to parse their contents for documentation, in-line explanations, etc.

**Avoid:**

```rego
# Example package with documentation
package example

import future.keywords.contains
import future.keywords.if

# E123: Deny non admin users.
# Only admin users are allowed to access these resources, see https://docs.example.com/policy/rule/E123
deny contains {
    "code": 401,
    "message": "Unauthorized due to policy rule (E123, https://docs.example.com/policy/rule/E123)",
} if {
    input.admin == false
}
```

**Prefer:**

```rego
# METADATA
# title: Example
# description: Example package with documentation
package example

import future.keywords.contains
import future.keywords.if

# METADATA
# title: Deny non admin users
# description: Only admin users are allowed to access these resources
# related_resources:
# - https://docs.example.com/policy/rule/E123
# custom:
#   code: 401
#   error_id: E123
deny contains {
    "code": metadata.custom.code,
    "message": sprintf("Unauthorized due to policy rule (%s, %s)", [
        metadata.custom.error_id,
        concat(",", [ref | ref := metadata.related_resources[_].ref]),
    ]),
} if {
    input.admin == false

    metadata := rego.metadata.rule()
}
```

**Notes/Exceptions:** Use regular comments inside of rule bodies, or for packages and rules you consider "internal".

### Get to Know the Built-in Functions

With more than 150 built-in functions tailor-made for policy evaluation, there's a good chance that some of them can help you accomplish your goal.

### Consider Using JSON Schemas for Type Checking

Providing JSON schemas for your `input` (and possibly `data`) enables strict type checking, letting you avoid simple but common mistakes like typos or referencing nested attributes in the wrong location.

---

## Style

### Prefer `snake_case` for Rule Names and Variables

The built-in functions use `snake_case` for naming — follow that convention for your own rules, functions, and variables.

**Avoid:**

```rego
userIsAdmin if "admin" in input.user.roles
```

**Prefer:**

```rego
user_is_admin if "admin" in input.user.roles
```

### Optionally, Use Leading Underscore for Internal Rules

While OPA doesn't have "private" rules, a common convention is to use a leading underscore for rules and functions intended to be internal to their package:

```rego
developers contains user if {
    some user in input.users
    _is_developer(user)
}

_is_developer(user) if {
    # some conditions
}

_is_developer(user) if {
    # some other conditions
}
```

### Keep Line Length ≤ 120 Characters

Long lines are tedious to read. Keep line length at 120 characters or below.

**Avoid:**

```rego
frontend_admin_users := [username | some user in input.users; "frontend" in user.domains; "admin" in user.roles; username := user.username]
```

**Prefer:**

```rego
frontend_admin_users := [username |
    some user in input.users
    "frontend" in user.domains
    "admin" in user.roles
    username := user.username
]
```

---

## Rules

### Use Helper Rules and Functions

For complex conditions, split them into multiple helper rules with descriptive names:

**Avoid:**

```rego
allow if {
    "developer" in input.user.roles
    input.request.method in {"GET", "HEAD"}
    startswith(input.request.path, "/docs")
}
```

**Prefer:**

```rego
allow if {
    is_developer
    read_request
    docs_path
}

is_developer if "developer" in input.user.roles

read_request if input.request.method in {"GET", "HEAD"}

docs_path if startswith(input.request.path, "/docs")
```

### Use Negation to Handle Undefined

Use the `not` keyword to handle undefined values when returning inverted results:

**Avoid:**

```rego
allow if input.request.user.admin == true
```

**Prefer:**

```rego
deny if not is_admin

is_admin if input.request.user.admin == true
```

### Consider Partial Helper Rules Over Comprehensions in Rule Bodies

For complex comprehensions, extract them to partial rules:

**Avoid:**

```rego
allow if {
    permitted_actions := {action |
        some action in data.permissions.actions
        action.user == input.user.name
        action.resource == input.request.resource
    }
    "write" in permitted_actions
}
```

**Prefer:**

```rego
allow if {
    "write" in permitted_actions
}

permitted_actions contains action if {
    some action in data.permissions.actions
    action.user == input.user.name
    action.resource == input.request.resource
}
```

### Avoid Prefixing Rules and Functions with `get_` or `list_`

In Rego, all rules are essentially "getters" — these prefixes add no value:

**Avoid:**

```rego
get_resources := ...
list_users := ...
```

**Prefer:**

```rego
resources := ...
users := ...
```

### Prefer Unconditional Assignment in Rule Head Over Rule Body

**Avoid:**

```rego
full_name := result if {
    result := concat(", ", [input.first_name, input.last_name])
}
```

**Prefer:**

```rego
full_name := concat(", ", [input.first_name, input.last_name])
```

---

## Variables and Data Types

### Use `in` to Check for Membership

**Avoid:**

```rego
matches if {
    "admin" == input.user.roles[_]
}
```

**Prefer:**

```rego
matches if {
    "admin" in input.user.roles
}
```

### Prefer `some .. in` for Iteration

**Avoid:**

```rego
host := data.network.hosts[_]
host.name == "webserver01"
```

**Prefer:**

```rego
some host in data.network.hosts
host.name == "webserver01"
```

### Use `every` to Express FOR ALL

**Avoid:**

```rego
all_non_root if {
    non_root_containers := {c |
        some c in input.request.object.spec.containers
        c.securityContext.runAsNonRoot == true
    }
    count(non_root_containers) == count(input.request.object.spec.containers)
}
```

**Prefer:**

```rego
all_non_root if {
    every container in input.request.object.spec.containers {
        container.securityContext.runAsNonRoot == true
    }
}
```

### Don't Use Unification Operator for Assignment or Comparison

Use `:=` for assignment and `==` for comparison:

**Avoid:**

```rego
x = 5        # assignment
x = input.y  # comparison
```

**Prefer:**

```rego
x := 5       # assignment
x == input.y # comparison
```

### Don't Use Undeclared Variables

Always declare local variables with `some` or `:=`:

**Avoid:**

```rego
allow if {
    some user in data.users
    user == input.user
    role := user.role     # ok
    role == "admin"
    permission = "read"   # bad - undeclared
}
```

**Prefer:**

```rego
allow if {
    some user in data.users
    user == input.user
    role := user.role
    role == "admin"
    some permission       # or: permission := "read"
    permission = "read"
}
```

### Prefer Sets Over Arrays (Where Applicable)

For unordered unique collections (roles, permissions), sets offer O(1) lookups vs O(n) for arrays:

**Avoid:**

```rego
roles := ["admin", "developer", "viewer"]
"admin" in roles  # O(n)
```

**Prefer:**

```rego
roles := {"admin", "developer", "viewer"}
"admin" in roles  # O(1)
```

---

## Functions

### Prefer Using Arguments Over `input`, `data`, or Rule References

Functions that depend only on arguments are easier to test and understand:

**Avoid:**

```rego
is_preferred_login_method(method) if {
    preferred_login_methods := {login_method |
        some login_method in data.authentication.all_login_methods
        login_method in input.user.login_methods
    }
    method in preferred_login_methods
}
```

**Prefer:**

```rego
is_preferred_login_method(method, user, all_login_methods) if {
    preferred_login_methods := {login_method |
        some login_method in all_login_methods
        login_method in user.login_methods
    }
    method in preferred_login_methods
}
```

### Avoid Using the Last Argument for the Return Value

Use assignment for return values rather than appending a variable to the argument list:

**Avoid:**

```rego
first_a := i if {
    indexof("answer", "a", i)
}
```

**Prefer:**

```rego
first_a := i if {
    i := indexof("answer", "a")
}
```

---

## Regex

### Use Raw Strings for Regex Patterns

Raw strings (backticks) avoid needing to escape special characters:

**Avoid:**

```rego
all_digits if {
    regex.match("[\\d]+", "12345")
}
```

**Prefer:**

```rego
all_digits if {
    regex.match(`[\d]+`, "12345")
}
```

---

## Packages

### Package Name Should Match File Location

Choose one convention and use it consistently:

**Matching directory and filename:**

```rego
# foo/bar.rego
package foo.bar
```

**Matching directory only:**

```rego
# foo/bar.rego
package foo
```

---

## Imports

### Prefer Importing Packages Over Rules and Functions

**Avoid:**

```rego
import data.user.is_admin

allow if is_admin
```

**Prefer:**

```rego
import data.user

allow if user.is_admin
```

### Avoid Importing `input`

Keep `input` references explicit to maintain clarity about data origin:

**Avoid:**

```rego
import input.request.context.user

# ... many lines of code later

fin_dept if {
    # where does "user" come from?
    contains(user.department, "finance")
}
```

**Prefer:**

```rego
fin_dept if {
    contains(input.request.context.user.department, "finance")
}
```

**Or use intermediate variables close to where they're referenced:**

```rego
fin_dept if {
    user := input.request.context.user
    contains(user.department, "finance")
}
```

**Notes/Exceptions:** Renaming `input` in domain-specific contexts (like Terraform policies) is generally acceptable:

```rego
import input as tfplan

violations contains message if {
    some change in tfplan.resource_changes
    # ...
}
```

---

## Modern Rego (v0.59.0+)

With the introduction of `import rego.v1` in OPA v0.59.0, explicit future keyword imports (`import future.keywords.if`, etc.) are no longer needed.

---

## Regal Linter Rules

The [Regal](https://github.com/StyraInc/regal) linter enforces many of these recommendations automatically:

| Recommendation | Regal Rule |
|----------------|------------|
| Use `opa fmt` | `opa-fmt` |
| Prefer `snake_case` | `prefer-snake-case` |
| Line length ≤ 120 | `line-length` |
| Avoid `get_`/`list_` prefixes | N/A |
| Unconditional assignment in head | `unconditional-assignment` |
| Use `in` for membership | N/A |
| Avoid unification for assignment | N/A |
| Use raw strings for regex | `non-raw-regex-pattern` |
| Prefer package imports | `prefer-package-imports` |
| Avoid importing input | `avoid-importing-input` |
| Avoid last argument return | `function-arg-return` |
| Avoid implicit future keywords | `implicit-future-keywords` |

---

## Contributing

This document is meant to reflect the style preferences and best practices as compiled by the OPA community. Contributions are welcome through GitHub issues before pull requests to allow discussion on style preferences.
