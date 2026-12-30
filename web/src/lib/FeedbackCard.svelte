<script lang="ts">
  // #146: asks for feedback once per minor release. The server decides whether it shows; nothing here talks to GitHub
  // until the operator clicks the link.
  import { onMount } from 'svelte';
  import { request } from './session.js';

  let url = $state('');

  onMount(async () => {
    try {
      const card = await request('/api/feedback');
      if (card.show) url = card.url;
    } catch {
      // The card is optional: a failed read never puts an error on the review page.
    }
  });

  function dismiss(action: 'later' | 'never') {
    url = '';
    // Not stored means the card comes back on the next visit, which is all the operator needs to know.
    void request('/api/feedback', { method: 'POST', body: { action } }).catch(() => {});
  }
</script>

{#if url}
  <section class="feedback" aria-label="Feedback">
    <p>
      <strong>How is DubTitlerr working for you?</strong>
      The form opens on GitHub with only your version filled in. Nothing is sent until you submit it there.
    </p>
    <div class="actions">
      <!-- The timeout lets the click follow the link before the card, and the link in it, goes away. -->
      <a
        href={url}
        target="_blank"
        rel="noopener noreferrer"
        onclick={() => setTimeout(() => dismiss('later'))}
      >
        Open the feedback form
      </a>
      <button class="secondary" onclick={() => dismiss('later')}>Not now</button>
      <button class="secondary" onclick={() => dismiss('never')}>Don’t ask again</button>
    </div>
  </section>
{/if}

<style>
  .feedback {
    margin-bottom: 16px;
    padding: 14px 16px;
    border: 1px solid var(--border);
    border-radius: 8px;
    background: var(--surface);
  }
  p {
    margin: 0 0 10px;
    line-height: 1.6;
  }
  strong {
    display: block;
  }
  .actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }
  a {
    color: inherit;
    text-decoration: underline;
    margin-right: 6px;
  }
</style>
