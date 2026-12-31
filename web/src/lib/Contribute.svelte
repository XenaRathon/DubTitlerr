<script lang="ts">
  // The Contribute action (#223). The server builds the submission and keeps its bytes; this shows them and, after a
  // confirmation, names that preview back. Nothing typed or held here is ever sent.
  import { onMount } from 'svelte';
  import { LoaderCircle, Send } from '@lucide/svelte';

  type Preview = {
    state: 'ready';
    token: string;
    address: string;
    rights: string;
    files: { name: string; use: string }[];
    fields: { name: string; value: string }[];
    body: string;
  };
  type Answer = { state: string; reasons?: string[]; message?: string; status_url?: string };

  let {
    api,
    target,
    label,
    offered = false,
  }: {
    api: (path: string, body?: object) => Promise<any>;
    target:
      | { kind: 'lines'; stem: string }
      | { kind: 'glossary'; show: string }
      | { kind: 'flag'; show: string; field: string; entry: string; value?: string };
    label: string;
    offered?: boolean; // the caller has already asked whether there is an intake address
  } = $props();

  // Hidden until the server says an intake address is configured.
  let enabled = $state(false);
  let open = $state(false);
  let busy = $state<'' | 'preview' | 'send'>('');
  let preview = $state<Preview | null>(null);
  let answer = $state<Answer | null>(null);
  let confirmed = $state(false);
  let dialog = $state<HTMLDialogElement>();

  onMount(async () => {
    if (offered) {
      enabled = true;
      return;
    }
    try {
      enabled = (await api('/api/contribute')).enabled === true;
    } catch {
      enabled = false;
    }
  });

  $effect(() => {
    if (open && dialog && !dialog.open) dialog.showModal();
  });

  const problem = (exc: unknown) => (exc instanceof Error ? exc.message : 'The server did not answer.');

  async function start() {
    open = true;
    busy = 'preview';
    preview = null;
    answer = null;
    confirmed = false;
    try {
      const result = await api('/api/contribute/preview', target);
      if (result.state === 'ready') preview = result;
      else answer = result;
    } catch (exc) {
      answer = { state: 'failed', message: problem(exc) };
    } finally {
      busy = '';
    }
  }

  async function send() {
    if (!preview || !confirmed || busy) return;
    busy = 'send';
    answer = null;
    try {
      answer = await api('/api/contribute/send', { token: preview.token, confirmed: true });
    } catch (exc) {
      // This computer's server did not answer, so what it did is unknown; the same preview is safe to send again.
      answer = { state: 'uncertain', message: `${problem(exc)} It may have been sent.` };
    } finally {
      busy = '';
    }
  }
</script>

{#if enabled}
  <button class="secondary contribute-button" type="button" onclick={() => void start()}>
    <Send size={15} aria-hidden="true" />{label}
  </button>
{/if}

{#if open}
  <dialog
    bind:this={dialog}
    class="help-panel contribute"
    aria-labelledby="contribute-title"
    onclose={() => (open = false)}
  >
    <div class="panel-title"><h2 id="contribute-title">{label}</h2></div>
    {#if busy === 'preview'}
      <p role="status"><LoaderCircle size={16} class="spin" /> Preparing what would be sent…</p>
      {#if target.kind === 'lines'}
        <p>This reads the public shared repository on GitHub. Nothing is sent to the intake.</p>
      {/if}
    {:else if answer?.state === 'sent'}
      <p class="notice success" role="status">Sent. It is checked before anything is published.</p>
      <p>
        <a href={answer.status_url} target="_blank" rel="noreferrer noopener">{answer.status_url}</a>
      </p>
      <p>
        Keep this link to follow your submission. It is also saved in <code>contributions.jsonl</code> in the config
        folder.
      </p>
    {:else}
      {#if answer?.state === 'refused'}
        <div class="notice failure" role="alert">
          <div>
            <strong>This cannot be sent.</strong>
            <ul>
              {#each answer.reasons ?? [] as reason, index (index)}<li>{reason}</li>{/each}
            </ul>
          </div>
        </div>
      {/if}
      {#if preview}
        <p>
          This is everything that would be sent to <code>{preview.address}</code>. Nothing has been sent yet.
        </p>
        <h3>Taken from</h3>
        <ul>
          {#each preview.files as file (file.name)}<li><code>{file.name}</code>: {file.use}</li>{/each}
        </ul>
        <h3>Fields sent</h3>
        <dl>
          {#each preview.fields as field (field.name)}
            <dt><code>{field.name}</code></dt>
            <dd>{field.value}</dd>
          {/each}
        </dl>
        <details>
          <summary>The exact request body</summary>
          <pre aria-label="Request body">{preview.body}</pre>
        </details>
        <label class="rights">
          <input type="checkbox" bind:checked={confirmed} disabled={busy === 'send'} />
          <span>{preview.rights}</span>
        </label>
      {/if}
      {#if answer?.state === 'failed'}<p class="notice failure" role="alert">{answer.message}</p>{/if}
      {#if answer?.state === 'uncertain'}<p class="notice info-notice" role="alert">{answer.message}</p>{/if}
    {/if}
    <div class="dialog-actions">
      <button class="secondary" type="button" onclick={() => dialog?.close()}>Close</button>
      {#if preview && answer?.state !== 'sent'}
        <button
          class="primary"
          type="button"
          onclick={() => void send()}
          disabled={!confirmed || busy !== ''}
        >
          {busy === 'send' ? 'Sending…' : answer ? 'Send again' : 'Send'}
        </button>
      {/if}
    </div>
  </dialog>
{/if}

<style>
  a {
    color: var(--ok);
    text-decoration: underline;
  }
  .contribute-button {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }
  dialog.contribute {
    width: 640px;
    max-height: calc(100dvh - 32px);
    overflow-y: auto;
    overflow-wrap: anywhere;
  }
  h3 {
    font-size: 13px;
    margin: 14px 0 6px;
  }
  ul {
    margin: 0;
    padding-left: 18px;
    font-size: 13px;
    line-height: 1.6;
  }
  dl {
    margin: 0;
    font-size: 13px;
  }
  dt {
    margin-top: 6px;
  }
  dd {
    margin: 0;
    color: var(--muted);
  }
  details {
    margin-top: 14px;
    font-size: 13px;
  }
  pre {
    max-height: 240px;
    overflow: auto;
    white-space: pre-wrap;
    font-size: 12px;
    background: var(--surface);
    border-radius: var(--radius);
    padding: 10px;
  }
  .rights {
    display: flex;
    gap: 10px;
    align-items: flex-start;
    margin-top: 14px;
    font-size: 13px;
    line-height: 1.6;
  }
  .dialog-actions {
    display: flex;
    gap: 8px;
    justify-content: flex-end;
    margin-top: 16px;
  }
</style>
