// Inspect only public port metadata; never print container environment credentials.
export async function reportLocalBindings(run, root, project) {
  const ids = await run(
    'docker',
    ['ps', '--filter', 'label=com.supabase.cli.project=' + project, '--format', '{{.ID}}'],
    root,
    { capture: true },
  );
  if (!ids) return;
  const output = await run(
    'docker',
    ['inspect', '--format', '{{json .NetworkSettings.Ports}}', ...ids.split(/\r?\n/)],
    root,
    { capture: true },
  );
  const exposed = output
    .split(/\r?\n/)
    .flatMap((line) =>
      Object.values(JSON.parse(line) ?? {}).flatMap((bindings) =>
        (bindings ?? []).filter((binding) => !['127.0.0.1', '::1'].includes(binding.HostIp)),
      ),
    );
  if (exposed.length) {
    console.warn(
      'Docker publishes Supabase beyond localhost despite the network binding option. ' +
        'Use a trusted development network and stop the stack when finished. See infra/README.md.',
    );
  }
}
