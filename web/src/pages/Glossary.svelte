<script lang="ts">
  import { onMount, tick } from 'svelte';
  import { ApiError } from '../lib/api.js';
  import {
    buildOp,
    communityEntryLabel,
    describeDownloadError,
    describeError,
    filterTerms,
    isDirty,
    previewAddedSummary,
    previewHardFixChoices,
    previewSkippedSummary,
    sortTerms,
    validateTerm,
  } from '../lib/glossary.js';
  import { isAdmin } from '../lib/roles.js';
  import { Search } from '@lucide/svelte';

  type Key = 'names' | 'phrases' | 'hard_fixes';

  // The same authenticated fetch wrapper App.svelte uses: GET when body is absent, POST otherwise.
  // `dirty` is bound by App.svelte so leaving this view with unsaved text can ask first.
  let {
    api,
    dirty = $bindable(false),
    role = 'user',
  }: { api: (path: string, body?: object) => Promise<any>; dirty?: boolean; role?: string } = $props();

  const TABS = ['names', 'phrases', 'hard_fixes'] as const;
  const TAB_LABELS: Record<Key, string> = { names: 'Names', phrases: 'Phrases', hard_fixes: 'Hard fixes' };

  let shows = $state<string[]>([]);
  let show = $state('');
  let version = $state('');
  let names = $state<string[]>([]);
  let phrases = $state<string[]>([]);
  let hardFixes = $state<Record<string, string>>({});
  let wiki = $state('');
  let wikiDraft = $state('');
  let wikiResult = $state<{ ok: boolean; text: string } | null>(null);
  let wikiBusy = $state(false);
  type CommunityEntry = {
    id: string;
    slug?: string;
    title?: string;
    year?: number;
    file?: string;
    sha256?: string;
  };
  type CommunityPreview = {
    source: { id: string; title?: string; slug?: string; sha256: string };
    added: {
      names?: string[];
      phrases?: string[];
      hard_fixes?: Record<string, string>;
      arc_aliases?: Record<string, string>;
      arc_waived?: string[];
      fields?: Record<string, unknown>;
    };
    available_hard_fixes?: Record<string, string>;
    skipped_reasons?: Array<{ field: string; key?: string; reason: string }>;
    conflicts: Array<{ field: string; key?: string; local: unknown; shared: unknown }>;
    rejected: Array<{ field: string; reason: string }>;
    changed: boolean;
    update_available: boolean;
    local_version: string;
  };
  let communityEntries = $state<CommunityEntry[]>([]);
  let communityMatched = $state<string[]>([]);
  let communityEntryId = $state('');
  let communityPreview = $state<CommunityPreview | null>(null);
  let communityError = $state('');
  let communityStatus = $state('');
  let communityLoading = $state(false);
  let communityBusy = $state(false);
  const communityAddedLines = $derived(communityPreview ? previewAddedSummary(communityPreview) : []);
  const communityHardFixChoices = $derived(communityPreview ? previewHardFixChoices(communityPreview) : []);
  const communitySkippedLines = $derived(communityPreview ? previewSkippedSummary(communityPreview) : []);
  let communitySelectedHardFixes = $state<string[]>([]);
  let tab = $state<Key>('names');
  let query = $state('');
  let status = $state('');
  let errorMsg = $state('');
  let note = $state('');
  let loading = $state(false);
  let saving = $state(false);
  let newTerm = $state('');
  let newValue = $state('');
  let editTerm = $state<string | null>(null);
  let editDraft = $state('');
  let editValue = $state('');
  let searchEl = $state<HTMLInputElement>();
  let newTermEl = $state<HTMLInputElement>();
  $effect(() => {
    dirty =
      isDirty({ newTerm, newValue, editTerm, editDraft, editValue, saved: hardFixes }) ||
      (isAdmin(role) && wikiDraft.trim() !== wiki);
  });

  const pairRows = $derived(
    tab === 'hard_fixes'
      ? (sortTerms(filterTerms(Object.entries(hardFixes), query)) as [string, string][])
      : [],
  );
  const textRows = $derived(
    tab === 'hard_fixes'
      ? []
      : (sortTerms(filterTerms(tab === 'names' ? names : phrases, query)) as string[]),
  );
  const limit = $derived(tab === 'names' ? 80 : 120);

  // `quiet` re-reads the lists without swapping the form out for "Loading…" (a save is in progress and the operator is
  // still looking at it); `clearForm: false` keeps the typed text, which a refused save must not throw away.
  async function loadDetail({ quiet = false, clearForm = true } = {}) {
    if (!show) return;
    if (!quiet) {
      loading = true;
      errorMsg = '';
    }
    try {
      const data = (await api('/api/glossary?show=' + encodeURIComponent(show))) as {
        version: string;
        names: string[];
        phrases: string[];
        hard_fixes: Record<string, string>;
        wiki?: string;
      };
      version = data.version;
      names = data.names;
      phrases = data.phrases;
      hardFixes = data.hard_fixes;
      wiki = data.wiki ?? '';
      if (clearForm) {
        wikiDraft = wiki;
        wikiResult = null;
        editTerm = null;
        newTerm = '';
        newValue = '';
      }
    } catch (exc) {
      errorMsg = exc instanceof Error ? exc.message : 'Could not load this glossary.';
    } finally {
      if (!quiet) loading = false;
    }
  }

  async function write(
    op: 'add' | 'update' | 'delete',
    term: string,
    value: string | null,
  ): Promise<boolean> {
    if (saving) return false; // a double click or a held Enter must not send the same edit twice
    errorMsg = '';
    status = '';
    note = '';
    const problem = validateTerm(tab, term, value);
    if (problem) {
      errorMsg = problem;
      return false;
    }
    saving = true;
    try {
      const res = (await api('/api/glossary', buildOp(show, op, tab, term, value, version))) as {
        version: string;
        reapply_hint?: boolean;
      };
      await loadDetail({ quiet: true });
      communityPreview = null;
      if (res.reapply_hint) note = 'Saved. Applies to episodes processed from now on.';
      else status = 'Saved.';
      return true;
    } catch (exc) {
      if (exc instanceof ApiError) {
        // 409: someone else saved first. Reload their version, then say so as an error, not a success.
        if (exc.status === 409) await loadDetail({ quiet: true, clearForm: false });
        errorMsg = describeError(exc.status, exc.payload as { error?: string });
      } else {
        errorMsg = exc instanceof Error ? exc.message : 'Request failed. Please try again.';
      }
      return false;
    } finally {
      saving = false;
      // The button that was just pressed is disabled while saving, which drops focus to <body>: put it back.
      await tick();
      (op === 'add' ? newTermEl : searchEl)?.focus();
    }
  }

  async function testWiki() {
    if (wikiBusy) return;
    wikiBusy = true;
    wikiResult = null;
    try {
      const res = (await api('/api/glossary/wiki-test', { url: wikiDraft.trim() })) as {
        ok: boolean;
        sitename?: string;
        api?: string;
        error?: string;
      };
      wikiResult = res.ok
        ? { ok: true, text: `Reachable: ${res.sitename} (${res.api})` }
        : { ok: false, text: `Not reachable: ${res.error} (${res.api})` };
    } catch (exc) {
      const msg =
        exc instanceof ApiError
          ? describeError(exc.status, exc.payload as { error?: string })
          : exc instanceof Error
            ? exc.message
            : 'Request failed. Please try again.';
      wikiResult = { ok: false, text: msg };
    } finally {
      wikiBusy = false;
    }
  }

  async function saveWiki() {
    if (saving || wikiBusy) return;
    errorMsg = '';
    status = '';
    note = '';
    saving = true;
    try {
      const res = (await api('/api/glossary', {
        show,
        expected_version: version,
        wiki: wikiDraft.trim(),
      })) as { reapply_hint?: boolean };
      await loadDetail({ quiet: true, clearForm: false }); // a half-typed term must survive a wiki save
      communityPreview = null;
      if (res.reapply_hint) note = 'Saved. Applies to episodes processed from now on.';
      else status = 'Saved.';
    } catch (exc) {
      if (exc instanceof ApiError) {
        if (exc.status === 409) await loadDetail({ quiet: true, clearForm: false });
        errorMsg = describeError(exc.status, exc.payload as { error?: string });
      } else {
        errorMsg = exc instanceof Error ? exc.message : 'Request failed. Please try again.';
      }
    } finally {
      saving = false;
    }
  }

  async function add() {
    await write('add', newTerm, tab === 'hard_fixes' ? newValue : null);
  }

  function startEdit(term: string) {
    editTerm = term;
    editDraft = term;
    editValue = tab === 'hard_fixes' ? (hardFixes[term] ?? '') : '';
    errorMsg = '';
  }

  async function saveEdit() {
    if (editTerm === null) return;
    if (tab === 'hard_fixes') await write('update', editTerm, editValue);
    else await write('update', editTerm, editDraft);
  }

  async function remove(term: string) {
    if (!window.confirm(`Delete "${term}" from ${show}? This cannot be undone.`)) return;
    await write('delete', term, null); // write() puts focus back on the search field: the deleted row is gone
  }

  function communityErrorMessage(exc: unknown): string {
    if (exc instanceof ApiError) return describeDownloadError(exc.status, exc.payload as { error?: string });
    if (exc instanceof Error) return `Nothing changed: ${exc.message}`;
    return 'Nothing changed: request failed.';
  }

  async function loadCommunity() {
    if (!show) {
      communityEntries = [];
      communityMatched = [];
      communityEntryId = '';
      return;
    }
    communityLoading = true;
    communityError = '';
    try {
      const data = (await api('/api/community/glossaries?show=' + encodeURIComponent(show))) as {
        entries?: CommunityEntry[];
        matched_ids?: string[];
      };
      communityEntries = Array.isArray(data.entries) ? data.entries : [];
      communityMatched = Array.isArray(data.matched_ids) ? data.matched_ids : [];
      if (!communityEntries.some((entry) => entry.id === communityEntryId)) {
        const matched = communityEntries.find((entry) => communityMatched.includes(entry.id));
        communityEntryId = (matched ?? communityEntries[0])?.id ?? '';
      }
    } catch (exc) {
      communityEntries = [];
      communityMatched = [];
      communityEntryId = '';
      communityPreview = null;
      communityError = communityErrorMessage(exc);
    } finally {
      communityLoading = false;
    }
  }

  async function previewCommunity() {
    if (!show || !communityEntryId || communityBusy || saving) return;
    communityBusy = true;
    communityError = '';
    communityStatus = '';
    communityPreview = null;
    communitySelectedHardFixes = [];
    try {
      const data = (await api(
        '/api/community/glossaries?show=' +
          encodeURIComponent(show) +
          '&entry=' +
          encodeURIComponent(communityEntryId),
      )) as { preview?: CommunityPreview };
      if (data.preview) communityPreview = data.preview;
      else communityError = 'Nothing changed: no preview was returned.';
    } catch (exc) {
      communityError = communityErrorMessage(exc);
    } finally {
      communityBusy = false;
    }
  }

  async function applyCommunity() {
    if (!show || !communityPreview || communityBusy || saving) return;
    communityBusy = true;
    communityError = '';
    communityStatus = '';
    const preview = communityPreview;
    try {
      const res = (await api('/api/community/glossaries/apply', {
        show,
        entry: preview.source.id,
        expected_version: preview.local_version,
        expected_sha256: preview.source.sha256,
        selected_hard_fixes: [...communitySelectedHardFixes],
      })) as { changed?: boolean; reapply_hint?: boolean };
      communityPreview = null;
      communitySelectedHardFixes = [];
      await loadDetail({ quiet: true, clearForm: false });
      await loadCommunity();
      communityStatus = res.changed
        ? 'Downloaded. Added only the new entries; local entries, fixes and review state are unchanged.'
        : 'Already up to date. Nothing changed.';
      if (res.reapply_hint) note = 'Applies to episodes processed from now on.';
    } catch (exc) {
      if (exc instanceof ApiError && exc.status === 409) {
        await loadDetail({ quiet: true, clearForm: false });
        await loadCommunity();
      }
      communityError = communityErrorMessage(exc);
    } finally {
      communityBusy = false;
    }
  }

  async function changeShow() {
    communityPreview = null;
    communitySelectedHardFixes = [];
    communityError = '';
    communityStatus = '';
    communityEntryId = '';
    await loadDetail();
    await loadCommunity();
  }

  onMount(() => {
    void (async () => {
      loading = true;
      try {
        const data = (await api('/api/glossary')) as { shows: string[] };
        shows = [...data.shows].sort((a, b) => a.localeCompare(b));
        if (shows.length > 0) {
          show = shows[0];
          await loadDetail();
          await loadCommunity();
        }
      } catch (exc) {
        errorMsg = exc instanceof Error ? exc.message : 'Could not load glossaries.';
      } finally {
        loading = false;
      }
    })();
  });
</script>

<section aria-label="Glossary editor">
  <header class="page-header">
    <h1 tabindex="-1">Glossary</h1>
  </header>
  <p class="page-sub">
    {#if show}Editing {show}{#if version}, version <span title={version}>
          {version.slice(0, 12)}
        </span>{/if}{:else}Names, phrases and hard fixes for each show.{/if}
  </p>

  {#if errorMsg}<p class="notice failure" role="alert">{errorMsg}</p>{/if}
  {#if status}<p class="notice success" role="status">{status}</p>{/if}
  {#if note}<p class="notice success" role="status">{note}</p>{/if}

  {#if !shows.length && !loading}
    <p class="page-sub">No deployed glossaries.</p>
  {:else}
    <div class="glossary-controls">
      <label for="glossary-show">Show</label>
      <select
        id="glossary-show"
        bind:value={show}
        onchange={() => void changeShow()}
        disabled={loading || saving}
      >
        {#each shows as name (name)}<option value={name}>{name}</option>{/each}
      </select>
      <div class="glossary-tabs">
        {#each TABS as key (key)}<button
            type="button"
            class="secondary"
            aria-pressed={tab === key}
            disabled={loading || saving}
            onclick={() => {
              tab = key;
              editTerm = null;
            }}
          >
            {TAB_LABELS[key]}
          </button>{/each}
      </div>
      <label class="search-field glossary-search">
        <Search size={16} aria-hidden="true" /><input
          bind:this={searchEl}
          bind:value={query}
          placeholder="Filter terms…"
          aria-label="Search terms"
        />
      </label>
    </div>

    {#if loading}
      <p class="page-sub">Loading glossary…</p>
    {:else if show}
      <div class="glossary-wiki">
        {#if isAdmin(role)}
          <form
            onsubmit={(e) => {
              e.preventDefault();
              void saveWiki();
            }}
          >
            <label for="glossary-wiki">Wiki</label>
            <input
              id="glossary-wiki"
              bind:value={wikiDraft}
              maxlength={300}
              placeholder="https://yugioh.fandom.com"
              autocomplete="off"
              spellcheck="false"
              aria-describedby="glossary-wiki-help"
            />
            <button
              class="secondary"
              type="button"
              disabled={wikiBusy || saving || !wikiDraft.trim()}
              onclick={() => void testWiki()}
            >
              Test wiki
            </button>
            <button class="primary" type="submit" disabled={saving || wikiBusy || wikiDraft.trim() === wiki}>
              Save wiki
            </button>
          </form>
        {:else}
          <p><span class="wiki-label">Wiki</span> {wiki || 'auto-detect'}</p>
        {/if}
        <p id="glossary-wiki-help" class="page-sub">
          Fandom or MediaWiki site URL, e.g. https://yugioh.fandom.com. Empty = auto-detect.
        </p>
        {#if wikiResult}<p class="notice {wikiResult.ok ? 'success' : 'failure'}" role="status">
            {wikiResult.text}
          </p>{/if}
      </div>
      <section class="glossary-community" aria-labelledby="glossary-community-title">
        <h2 id="glossary-community-title">Community glossaries</h2>
        <p class="page-sub">
          Download the shared glossary for this show. A download only adds missing entries; your local
          entries, fixes and review state stay unchanged.
        </p>
        {#if communityError}<p class="notice failure" role="alert">{communityError}</p>{/if}
        {#if communityStatus}<p class="notice success" role="status">{communityStatus}</p>{/if}
        {#if communityLoading}
          <p class="page-sub">Loading community glossaries…</p>
        {:else if communityEntries.length === 0}
          <p class="page-sub">No community glossaries are available right now.</p>
        {:else}
          <div class="community-controls">
            <label for="community-entry">Shared glossary</label>
            <select
              id="community-entry"
              bind:value={communityEntryId}
              disabled={communityBusy || saving}
              onchange={() => {
                communityPreview = null;
                communitySelectedHardFixes = [];
              }}
            >
              {#each communityEntries as entry (entry.id)}
                <option value={entry.id}>
                  {communityEntryLabel(entry, communityMatched.includes(entry.id))}
                </option>
              {/each}
            </select>
            <button
              class="secondary"
              type="button"
              disabled={communityBusy || saving || !communityEntryId}
              onclick={() => void previewCommunity()}
            >
              {communityBusy ? 'Working…' : 'Preview merge'}
            </button>
          </div>
          {#if communityPreview}
            <div class="community-preview" aria-label="Community merge preview">
              <p class="community-source">
                <strong>{communityPreview.source.title ?? communityPreview.source.id}</strong>
                {#if communityPreview.source.sha256}<span class="muted">
                    · {communityPreview.source.sha256.slice(0, 12)}
                  </span>{/if}
              </p>
              {#if communityAddedLines.length > 0}
                <h3>Would add</h3>
                <ul>
                  {#each communityAddedLines as line (line)}<li>{line}</li>{/each}
                </ul>
              {:else if communityHardFixChoices.length === 0}
                <p class="page-sub">Nothing new to add.</p>
              {/if}
              {#if communityHardFixChoices.length > 0}
                <h3>Shared hard fixes (tick to add)</h3>
                <p class="page-sub">
                  Shared hard fixes are never added automatically. Tick each one you want to add.
                </p>
                <ul>
                  {#each communityHardFixChoices as choice (choice.key)}
                    <li>
                      <label>
                        <input type="checkbox" value={choice.key} bind:group={communitySelectedHardFixes} />
                        {choice.label}
                      </label>
                    </li>
                  {/each}
                </ul>
              {/if}
              {#if communitySkippedLines.length > 0}
                <h3>Skipped (not added)</h3>
                <ul>
                  {#each communitySkippedLines as line (line)}<li>{line}</li>{/each}
                </ul>
              {/if}
              {#if communityPreview.conflicts.length > 0}
                <h3>Conflicts (local kept)</h3>
                <ul>
                  {#each communityPreview.conflicts as conflict (`${conflict.field}:${conflict.key ?? ''}`)}
                    <li>
                      Conflict: {conflict.field}{#if conflict.key}
                        {conflict.key}{/if} — local {JSON.stringify(conflict.local)} kept, shared {JSON.stringify(
                        conflict.shared,
                      )} skipped
                    </li>
                  {/each}
                </ul>
              {/if}
              {#if communityPreview.rejected.length > 0}
                <h3>Rejected from shared file</h3>
                <ul>
                  {#each communityPreview.rejected as rejected (`${rejected.field}:${rejected.reason}`)}
                    <li>Rejected: {rejected.field} — {rejected.reason}</li>
                  {/each}
                </ul>
              {/if}
              {#if isAdmin(role)}
                <button
                  class="primary"
                  type="button"
                  disabled={communityBusy || saving}
                  onclick={() => void applyCommunity()}
                >
                  Download / update
                </button>
              {:else}
                <p class="page-sub">Only an admin can apply a community glossary.</p>
              {/if}
            </div>
          {/if}
        {/if}
      </section>
      <form
        class="glossary-add"
        onsubmit={(e) => {
          e.preventDefault();
          void add();
        }}
      >
        <label for="glossary-new-term">New term</label>
        <input
          id="glossary-new-term"
          bind:this={newTermEl}
          bind:value={newTerm}
          maxlength={limit}
          placeholder={tab === 'hard_fixes' ? 'Misheard text' : 'Term to add'}
          autocomplete="off"
          spellcheck="false"
        />
        {#if tab === 'hard_fixes'}
          <label for="glossary-new-value">Replacement</label>
          <input
            id="glossary-new-value"
            bind:value={newValue}
            maxlength={limit}
            placeholder="Correct text"
            autocomplete="off"
            spellcheck="false"
          />
        {/if}
        <button class="primary" type="submit" disabled={saving || !newTerm.trim()}>Add term</button>
      </form>

      {#if tab === 'hard_fixes'}
        <table class="data-table glossary-table">
          <thead>
            <tr><th scope="col">Misheard</th><th scope="col">Replacement</th><th scope="col">Actions</th></tr>
          </thead>
          <tbody>
            {#each pairRows as [term, value], i (term)}
              <tr>
                {#if editTerm === term}
                  <td>{term}</td>
                  <td>
                    <label for="glossary-edit-{i}">Replacement</label>
                    <input
                      id="glossary-edit-{i}"
                      bind:value={editValue}
                      maxlength={limit}
                      autocomplete="off"
                      spellcheck="false"
                    />
                  </td>
                  <td>
                    <button class="primary" type="button" disabled={saving} onclick={() => void saveEdit()}>
                      Save
                    </button>
                    <button
                      class="secondary"
                      type="button"
                      disabled={saving}
                      onclick={() => (editTerm = null)}
                    >
                      Cancel
                    </button>
                  </td>
                {:else}
                  <td>{term}</td>
                  <td>{value}</td>
                  <td>
                    <button class="secondary" type="button" disabled={saving} onclick={() => startEdit(term)}>
                      Edit
                    </button>
                    <button
                      class="secondary danger"
                      type="button"
                      disabled={saving}
                      onclick={() => void remove(term)}
                    >
                      Delete
                    </button>
                  </td>
                {/if}
              </tr>
            {:else}
              <tr><td class="empty-row" colspan="3">No terms match.</td></tr>
            {/each}
          </tbody>
        </table>
      {:else}
        <table class="data-table glossary-table">
          <thead><tr><th scope="col">Term</th><th scope="col">Actions</th></tr></thead>
          <tbody>
            {#each textRows as term, i (i + ':' + term)}
              <tr>
                {#if editTerm === term}
                  <td>
                    <label for="glossary-edit-{i}">Term</label>
                    <input
                      id="glossary-edit-{i}"
                      bind:value={editDraft}
                      maxlength={limit}
                      autocomplete="off"
                      spellcheck="false"
                    />
                  </td>
                  <td>
                    <button class="primary" type="button" disabled={saving} onclick={() => void saveEdit()}>
                      Save
                    </button>
                    <button
                      class="secondary"
                      type="button"
                      disabled={saving}
                      onclick={() => (editTerm = null)}
                    >
                      Cancel
                    </button>
                  </td>
                {:else}
                  <td>{term}</td>
                  <td>
                    <button class="secondary" type="button" disabled={saving} onclick={() => startEdit(term)}>
                      Edit
                    </button>
                    <button
                      class="secondary danger"
                      type="button"
                      disabled={saving}
                      onclick={() => void remove(term)}
                    >
                      Delete
                    </button>
                  </td>
                {/if}
              </tr>
            {:else}
              <tr><td class="empty-row" colspan="2">No terms match.</td></tr>
            {/each}
          </tbody>
        </table>
      {/if}
    {/if}
  {/if}
</section>

<style>
  .glossary-controls {
    display: grid;
    grid-template-columns: max-content minmax(0, 16rem) 1fr;
    align-items: center;
    gap: 10px 12px;
    margin-bottom: 16px;
  }
  .glossary-controls > label {
    color: var(--muted);
  }
  .glossary-tabs,
  .glossary-search {
    grid-column: 1 / -1;
  }
  .glossary-search {
    max-width: 24rem;
  }
  /* Tabs stay toggle buttons (aria-pressed); the pressed one reads as the selected tab. */
  .glossary-tabs {
    display: flex;
    gap: 0;
    flex-wrap: wrap;
    border-bottom: 1px solid var(--border);
  }
  .glossary-tabs button {
    background: transparent;
    border: 0;
    border-bottom: 2px solid transparent;
    border-radius: 0;
    color: var(--muted);
    margin-bottom: -1px;
  }
  .glossary-tabs button:hover:not(:disabled) {
    background: var(--surface);
    color: var(--text);
  }
  .glossary-tabs button[aria-pressed='true'] {
    color: var(--text);
    border-bottom-color: var(--accent);
  }
  .glossary-community {
    margin-bottom: 16px;
    padding-bottom: 16px;
    border-bottom: 1px solid var(--border);
  }
  .glossary-community h2 {
    font-size: 1.05rem;
    margin: 0 0 4px;
  }
  .community-controls {
    display: flex;
    gap: 8px;
    align-items: center;
    flex-wrap: wrap;
  }
  .community-controls label {
    color: var(--muted);
  }
  .community-controls select {
    flex: 1 1 20rem;
    max-width: 32rem;
  }
  .community-preview {
    margin-top: 12px;
  }
  .community-preview h3 {
    font-size: 0.95rem;
    margin: 10px 0 4px;
  }
  .community-preview ul {
    margin: 0;
    padding-left: 1.2rem;
  }
  .community-source .muted {
    color: var(--muted);
  }
  .glossary-add {
    display: flex;
    gap: 8px;
    align-items: center;
    flex-wrap: wrap;
    margin-bottom: 16px;
  }
  .glossary-wiki {
    margin-bottom: 16px;
  }
  .glossary-wiki form {
    display: flex;
    gap: 8px;
    align-items: center;
    flex-wrap: wrap;
  }
  .glossary-wiki label,
  .wiki-label {
    color: var(--muted);
  }
  .glossary-wiki input {
    flex: 1 1 20rem;
    max-width: 32rem;
  }
  .glossary-add > label {
    color: var(--muted);
  }
  .glossary-table td:last-child {
    white-space: nowrap;
    width: 1%;
  }
  .glossary-table td button + button {
    margin-left: 6px;
  }
  .glossary-table td input {
    width: 100%;
  }
  /* The inline edit label is read by screen readers; sighted users see the field in place of the term. */
  .glossary-table td label {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
    white-space: nowrap;
  }
</style>
