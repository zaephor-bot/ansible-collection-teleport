# Molecule scaffold

`default/` is the template scenario for the collection's roles. To add a
scenario for a role, copy this directory to
`roles/<role>/molecule/<scenario>/`, point `converge.yml` at the role and
`verify.yml` at its assertions, then run it through nox, which stages the
collection so that `zaephor.teleport.<role>` resolves:

```console
$ nox -s molecule -- roles/<role>/molecule/<scenario> test
```

The scaffold uses molecule's `default` driver and the `ansible` verifier:
molecule provisions nothing, so the platform names are the hosts the
scenario converges on. Keep them under `example.com` until real test
endpoints exist; never commit real hostnames or credentials.
