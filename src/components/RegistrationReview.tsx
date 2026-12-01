import React, { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  UserPlus,
  Phone,
  MapPin,
  Clock,
  CheckCircle2,
  XCircle,
  Loader2,
  AlertTriangle,
  Inbox,
  Search,
  Undo2,
} from 'lucide-react';

import { api } from '../lib/api';
import type { Citizen, RegistrationRequest, RegistrationStatus } from '../lib/api';
import { useQuery, useMutation } from '../lib/useApi';
import { CitizenEditor } from './CitizenManagement';

/**
 * The officer's queue of account applications.
 *
 * The whole screen exists to make one decision safe: which resident record
 * this applicant actually is. A citizen account can read that person's income,
 * documents, family and grievances, so approving the wrong match hands one
 * villager another villager's file.
 *
 * The server ranks candidates and says why; it does not choose. Nothing here
 * approves automatically, however confident a suggestion looks.
 *
 * Three things this screen could not do, and now can:
 *
 * 1. Take a selection back. Picking a row was one-way, so an officer who
 *    clicked the only selectable candidate to look at it was left with the
 *    wrong person chosen and the approve button live.
 * 2. Reach someone the suggestions missed. A resident registered under their
 *    formal name who applies under the name the village uses is on the
 *    register and nowhere in the list; the officer can search for them.
 * 3. Approve someone who is on no register yet. A person who has just moved
 *    in had nothing to be selected, so their application could only be
 *    rejected. The officer can add them to the register from here, as they
 *    would at the counter, and the account is then theirs.
 *
 * And one thing it now does before the click rather than after: it says in
 * words whose file the account will open, and when that file is in a different
 * name it will not go ahead without a written reason. The server enforces the
 * same rule; this only saves the officer the round trip.
 */

const STATUS_STYLES: Record<RegistrationStatus, string> = {
  pending: 'bg-amber-50 text-amber-800 border-amber-200',
  approved: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  rejected: 'bg-rose-50 text-rose-700 border-rose-200',
};

const formatDate = (iso: string, language: string) =>
  new Date(iso).toLocaleDateString(language === 'mr' ? 'mr-IN' : 'en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });

/** The record an approval would bind the account to, however it was reached. */
interface Chosen {
  citizenId: string;
  name: string;
  nameMr: string;
  /** Null when the server has not compared the names — a record the officer
   *  searched for. The server still does, at approval. */
  nameDiffers: boolean | null;
}

const RecordRow: React.FC<{
  citizenId: string;
  name: string;
  nameMr: string;
  age: number;
  ward: number;
  phone: string | null;
  /** Why this row is here: the server's reasons, or how the officer reached it. */
  because: string;
  badge?: string;
  blocked?: boolean;
  selected: boolean;
  onToggle: () => void;
}> = ({ citizenId, name, nameMr, age, ward, phone, because, badge, blocked, selected, onToggle }) => {
  const { t, i18n } = useTranslation();

  return (
    <button
      type="button"
      disabled={blocked}
      aria-pressed={selected}
      onClick={onToggle}
      className={`w-full text-left p-3 rounded-lg border transition-all ${
        blocked
          ? 'border-slate-200 bg-slate-50 opacity-70 cursor-not-allowed'
          : selected
            ? 'border-govnavy bg-govnavy/5 ring-2 ring-govnavy/20'
            : 'border-slate-200 bg-white hover:border-govnavy/40'
      }`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm font-bold text-govblue-900 truncate">
            {i18n.language === 'mr' ? nameMr : name}
          </p>
          <p className="text-[11px] text-slate-500 font-semibold mt-0.5">
            {citizenId} · {age} · {t('auth.ward')} {ward}
            {phone ? ` · ${phone}` : ''}
          </p>
          <p className="text-[11px] text-slate-500 mt-1.5 leading-relaxed">{because}</p>
        </div>

        <div className="shrink-0 text-right">
          {blocked ? (
            <span className="inline-block px-2 py-0.5 rounded text-[10px] font-bold bg-slate-200 text-slate-600">
              {t('registrations.already_has_account')}
            </span>
          ) : (
            <span
              className={`inline-block px-2 py-0.5 rounded text-[10px] font-bold ${
                selected ? 'bg-govnavy text-white' : 'bg-slate-100 text-slate-600'
              }`}
            >
              {selected ? t('registrations.selected_undo') : t('registrations.select_resident')}
            </span>
          )}
          {badge && <p className="text-[10px] text-slate-400 font-mono mt-1">{badge}</p>}
        </div>
      </div>
    </button>
  );
};

const ApplicationCard: React.FC<{
  request: RegistrationRequest;
  onDecided: () => void;
}> = ({ request, onDecided }) => {
  const { t, i18n } = useTranslation();
  const [chosen, setChosen] = useState<Chosen | null>(null);
  const [note, setNote] = useState('');

  // Looking beyond the suggestions.
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [adding, setAdding] = useState(false);
  // A resident added from this card. Kept here rather than re-read from the
  // server's suggestions: refetching the queue would rebuild every card and
  // lose what the officer had chosen on the others.
  const [added, setAdded] = useState<Citizen | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => setSearch(searchInput.trim()), 300);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const found = useQuery<Citizen[]>(
    () => (search.length >= 2 ? api.citizens.list({ search }) : Promise.resolve([])),
    [search],
  );

  const decide = useMutation(
    (approve: boolean) =>
      api.auth.decideRegistration(request.id, {
        approve,
        citizenId: approve ? chosen?.citizenId : undefined,
        reviewNote: note.trim() || undefined,
      }),
    onDecided,
  );

  const settled = request.status !== 'pending';
  const suggestedIds = new Set(request.suggestedMatches.map((match) => match.citizenId));
  const foundRows = (found.data ?? [])
    .filter((row) => !suggestedIds.has(row.id) && row.id !== added?.id)
    .slice(0, 6);

  const toggle = (next: Chosen) => {
    decide.clearError();
    setChosen(chosen?.citizenId === next.citizenId ? null : next);
  };

  // The server refuses this combination; saying so here spares the round trip.
  const needsReason = chosen?.nameDiffers === true && !note.trim();
  const chosenName = chosen ? (i18n.language === 'mr' ? chosen.nameMr : chosen.name) : '';

  return (
    <article className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
      <header className="p-4 border-b border-slate-100 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="text-base font-black text-govblue-900 truncate m-0">
            {request.fullName}
          </h3>
          <p className="text-xs text-slate-500 font-semibold truncate">{request.email}</p>
          <div className="flex flex-wrap gap-x-4 gap-y-1 mt-2 text-[11px] text-slate-500 font-semibold">
            <span className="inline-flex items-center gap-1">
              <Clock size={12} />
              {t('registrations.applied')} {formatDate(request.createdAt, i18n.language)}
            </span>
            {request.phone && (
              <span className="inline-flex items-center gap-1">
                <Phone size={12} />
                {request.phone}
              </span>
            )}
            {!request.villageId && (
              <span className="inline-flex items-center gap-1 text-amber-700">
                <MapPin size={12} />
                {t('registrations.no_village')}
              </span>
            )}
            {request.claimedWard !== null && (
              <span>
                {t('registrations.claims_ward')} {request.claimedWard}
              </span>
            )}
          </div>
        </div>

        <span
          className={`shrink-0 px-2.5 py-1 rounded border text-[10px] font-black uppercase ${
            STATUS_STYLES[request.status]
          }`}
        >
          {t(`registrations.${request.status}`)}
        </span>
      </header>

      {request.note && (
        <p className="px-4 pt-3 text-xs text-slate-600 leading-relaxed italic">
          “{request.note}”
        </p>
      )}

      {!settled && (
        <div className="p-4 space-y-3">
          <p className="text-[10px] font-black uppercase tracking-wide text-slate-400">
            {t('registrations.candidates')}
          </p>

          {request.suggestedMatches.length === 0 ? (
            <div className="flex gap-2 p-3 rounded bg-amber-50 border border-amber-200 text-[11px] text-amber-900 font-semibold leading-relaxed">
              <AlertTriangle size={16} className="shrink-0 mt-0.5" />
              <span>{t('registrations.no_candidates')}</span>
            </div>
          ) : (
            <div className="space-y-2">
              {request.suggestedMatches.map((match) => (
                <RecordRow
                  key={match.citizenId}
                  citizenId={match.citizenId}
                  name={match.name}
                  nameMr={match.nameMr}
                  age={match.age}
                  ward={match.ward}
                  phone={match.phone}
                  because={`${t('registrations.why')}: ${match.reasons.join(' · ')}`}
                  badge={`${Math.round(match.confidence * 100)}%`}
                  blocked={match.alreadyHasAccount}
                  selected={chosen?.citizenId === match.citizenId}
                  onToggle={() =>
                    toggle({
                      citizenId: match.citizenId,
                      name: match.name,
                      nameMr: match.nameMr,
                      nameDiffers: match.nameDiffers,
                    })
                  }
                />
              ))}
            </div>
          )}

          {/* Beyond the suggestions: search the register, or add to it. */}
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-2.5">
            <p className="text-[10px] font-black uppercase tracking-wide text-slate-400">
              {t('registrations.not_listed')}
            </p>

            <div className="relative">
              <Search size={13} className="absolute left-2.5 top-2.5 text-slate-400" />
              <input
                type="search"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder={t('registrations.search_register')}
                aria-label={t('registrations.search_register')}
                className="w-full pl-8 pr-3 py-2 border border-slate-200 rounded bg-white text-xs text-slate-800 font-medium focus:outline-none focus:ring-2 focus:ring-govnavy/30"
              />
            </div>

            {found.error && (
              <p role="alert" className="text-[11px] text-rose-700 font-semibold">
                {found.error}
              </p>
            )}
            {search.length >= 2 && !found.loading && !found.error && foundRows.length === 0 && (
              <p className="text-[11px] text-slate-500">{t('registrations.search_none')}</p>
            )}
            {foundRows.map((row) => (
              <RecordRow
                key={row.id}
                citizenId={row.id}
                name={row.name}
                nameMr={row.nameMr}
                age={row.age}
                ward={row.ward}
                phone={row.phone}
                because={t('registrations.found_by_search')}
                selected={chosen?.citizenId === row.id}
                onToggle={() =>
                  toggle({ citizenId: row.id, name: row.name, nameMr: row.nameMr, nameDiffers: null })
                }
              />
            ))}

            {added && (
              <RecordRow
                citizenId={added.id}
                name={added.name}
                nameMr={added.nameMr}
                age={added.age}
                ward={added.ward}
                phone={added.phone}
                because={t('registrations.added_now')}
                selected={chosen?.citizenId === added.id}
                onToggle={() =>
                  toggle({
                    citizenId: added.id,
                    name: added.name,
                    nameMr: added.nameMr,
                    nameDiffers: null,
                  })
                }
              />
            )}

            {!added && (
              <div className="space-y-1">
                <button
                  type="button"
                  onClick={() => setAdding(true)}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded border border-govnavy/30 bg-white text-govnavy hover:bg-govblue-50 text-[11px] font-bold transition-colors"
                >
                  <UserPlus size={13} />
                  {t('registrations.add_to_register')}
                </button>
                <p className="text-[10px] text-slate-500 leading-relaxed">
                  {t('registrations.add_hint')}
                </p>
              </div>
            )}
          </div>

          {/* What approving will do, in words, before it is done. */}
          {chosen ? (
            <div className="rounded-lg border border-govblue-200 bg-govblue-50 p-3 space-y-1.5">
              <p className="text-[11px] text-slate-700 leading-relaxed">
                {t('registrations.will_see', {
                  applicant: request.fullName,
                  resident: chosenName,
                  id: chosen.citizenId,
                })}
              </p>
              <button
                type="button"
                onClick={() => {
                  decide.clearError();
                  setChosen(null);
                }}
                className="inline-flex items-center gap-1 text-[11px] font-bold text-govnavy hover:underline"
              >
                <Undo2 size={12} />
                {t('registrations.undo_selection')}
              </button>
            </div>
          ) : (
            <p className="text-[10px] text-slate-500 leading-relaxed">
              {t('registrations.nothing_chosen')}
            </p>
          )}

          <div className="space-y-1.5">
            <label
              htmlFor={`note-${request.id}`}
              className="block text-[10px] font-black uppercase tracking-wide text-slate-400"
            >
              {t('registrations.review_note')}
            </label>
            <textarea
              id={`note-${request.id}`}
              rows={2}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              className="w-full px-3 py-2 border border-slate-200 rounded text-xs text-slate-800 font-medium focus:outline-none focus:ring-2 focus:ring-govnavy/30"
            />
            <p className="text-[10px] text-slate-500 leading-relaxed">
              {t('registrations.review_note_hint')}
            </p>
          </div>

          {needsReason && (
            <p className="flex gap-2 p-2.5 rounded bg-amber-50 border border-amber-200 text-[11px] text-amber-900 font-semibold leading-relaxed">
              <AlertTriangle size={14} className="shrink-0 mt-0.5" />
              <span>
                {t('registrations.name_differs', {
                  applicant: request.fullName,
                  resident: chosenName,
                })}
              </span>
            </p>
          )}

          {decide.error && (
            <p role="alert" className="text-xs text-rose-700 font-semibold">
              {decide.error}
            </p>
          )}

          <div className="flex gap-2 pt-1">
            <button
              type="button"
              disabled={!chosen || needsReason || decide.saving}
              onClick={() => decide.run(true)}
              className="flex-1 py-2.5 bg-govgreen hover:bg-emerald-700 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded font-bold text-xs flex items-center justify-center gap-1.5 transition-all"
            >
              {decide.saving ? (
                <Loader2 size={14} className="animate-spin" />
              ) : (
                <CheckCircle2 size={14} />
              )}
              <span>{t('registrations.approve')}</span>
            </button>
            <button
              type="button"
              disabled={decide.saving}
              onClick={() => decide.run(false)}
              className="px-4 py-2.5 border border-rose-200 text-rose-700 hover:bg-rose-50 disabled:opacity-50 rounded font-bold text-xs flex items-center justify-center gap-1.5 transition-all"
            >
              <XCircle size={14} />
              <span>{t('registrations.reject')}</span>
            </button>
          </div>
        </div>
      )}

      {settled && request.reviewNote && (
        <p className="px-4 pb-4 pt-2 text-xs text-slate-600 leading-relaxed">
          {request.reviewNote}
        </p>
      )}

      {adding && (
        <CitizenEditor
          citizen={null}
          prefill={{
            name: request.fullName,
            ward: request.claimedWard,
            phone: request.phone,
          }}
          onClose={() => setAdding(false)}
          onSaved={(saved) => {
            setAdding(false);
            setAdded(saved);
            decide.clearError();
            setChosen({
              citizenId: saved.id,
              name: saved.name,
              nameMr: saved.nameMr,
              nameDiffers: null,
            });
          }}
        />
      )}
    </article>
  );
};

export const RegistrationReview: React.FC = () => {
  const { t } = useTranslation();
  const [filter, setFilter] = useState<'pending' | 'all'>('pending');

  const { data, loading, error, refetch } = useQuery(
    () => api.auth.registrations(filter),
    [filter],
  );

  const requests = data ?? [];

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-xl font-black text-govblue-900 tracking-tight m-0 flex items-center gap-2">
            <UserPlus size={20} className="text-govnavy" />
            {t('registrations.title')}
          </h2>
          <p className="text-xs text-slate-500 font-semibold mt-1">
            {t('registrations.subtitle')}
          </p>
        </div>

        <div className="flex gap-1 bg-slate-100 p-1 rounded-lg border border-slate-200">
          {(['pending', 'all'] as const).map((key) => (
            <button
              key={key}
              type="button"
              onClick={() => setFilter(key)}
              className={`px-3 py-1.5 rounded-md text-xs font-bold transition-all ${
                filter === key
                  ? 'bg-white text-govnavy shadow-sm border border-slate-200'
                  : 'text-slate-500 hover:text-slate-900'
              }`}
            >
              {t(`registrations.filter_${key}`)}
            </button>
          ))}
        </div>
      </header>

      {error && (
        <p role="alert" className="p-3 rounded bg-rose-50 border border-rose-200 text-xs text-rose-700 font-semibold">
          {error}
        </p>
      )}

      {loading ? (
        <p className="flex items-center gap-2 text-xs text-slate-500 font-semibold">
          <Loader2 size={14} className="animate-spin" />
          {t('registrations.loading')}
        </p>
      ) : requests.length === 0 ? (
        <div className="text-center py-16 bg-white rounded-xl border border-dashed border-slate-300">
          <Inbox size={32} className="mx-auto text-slate-300" />
          <p className="text-sm font-bold text-slate-600 mt-3">{t('registrations.empty')}</p>
          <p className="text-xs text-slate-400 mt-1">{t('registrations.empty_hint')}</p>
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {requests.map((request) => (
            <ApplicationCard key={request.id} request={request} onDecided={refetch} />
          ))}
        </div>
      )}
    </div>
  );
};
