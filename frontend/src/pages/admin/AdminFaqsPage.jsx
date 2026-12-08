import { useCallback, useEffect, useState } from 'react';
import { AdminHeader } from '../../components/admin/AdminHeader';
import { AdminSidebar } from '../../components/admin/AdminSidebar';
import {
  createAdminFaq,
  fetchAdminFaqs,
  fetchDashboardSummary,
  updateAdminFaq,
} from '../../services/adminService';

const EMPTY_FORM = {
  event_id: 1,
  category: '',
  question: '',
  answer: '',
  keywords: '',
  is_approved: true,
  is_active: true,
};

export function AdminFaqsPage({
  admin,
  currentPath,
  onNavigate,
  onLogout,
  onUnauthorized,
}) {
  const [faqs, setFaqs] = useState([]);
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  useEffect(() => {
    document.title = 'FAQ Knowledge Base | EventFlow Admin';
  }, []);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError('');
    const [faqRes, dashRes] = await Promise.all([
      fetchAdminFaqs(),
      fetchDashboardSummary(),
    ]);

    if (faqRes.status === 401 || faqRes.status === 403 || dashRes.status === 401) {
      onUnauthorized?.();
      return;
    }

    if (faqRes.ok && faqRes.data) {
      setFaqs(faqRes.data.items || []);
    } else {
      setError(faqRes.message || 'Unable to load FAQ entries.');
    }

    if (dashRes.ok && dashRes.data?.events) {
      setEvents(dashRes.data.events);
    }

    setLoading(false);
  }, [onUnauthorized]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (saving) return;
    setSaving(true);
    setError('');

    const payload = {
      category: form.category.trim(),
      question: form.question.trim(),
      answer: form.answer.trim(),
      keywords: form.keywords.trim(),
      is_approved: Boolean(form.is_approved),
      is_active: Boolean(form.is_active),
    };

    const res = editingId
      ? await updateAdminFaq(editingId, payload)
      : await createAdminFaq({ ...payload, event_id: Number(form.event_id) || 1 });

    if (res.status === 401 || res.status === 403) {
      onUnauthorized?.();
      return;
    }

    if (res.ok) {
      setEditingId(null);
      setForm(EMPTY_FORM);
      await loadData();
    } else {
      setError(res.message || 'Could not save FAQ entry.');
    }
    setSaving(false);
  };

  const startEdit = (faq) => {
    setEditingId(faq.id);
    setForm({
      event_id: faq.event_id,
      category: faq.category,
      question: faq.question,
      answer: faq.answer,
      keywords: faq.keywords || '',
      is_approved: faq.is_approved,
      is_active: faq.is_active,
    });
  };

  const toggleFlag = async (faq, field) => {
    const res = await updateAdminFaq(faq.id, { [field]: !faq[field] });
    if (res.status === 401 || res.status === 403) {
      onUnauthorized?.();
      return;
    }
    if (res.ok) {
      await loadData();
    } else {
      setError(res.message || 'Could not update FAQ status.');
    }
  };

  return (
    <div className="admin-shell">
      <AdminSidebar
        currentPath={currentPath}
        onNavigate={onNavigate}
        mobileOpen={mobileNavOpen}
        onCloseMobile={() => setMobileNavOpen(false)}
      />

      <div className="admin-main-area">
        <AdminHeader
          title="Approved FAQ Knowledge Base"
          admin={admin}
          onLogout={onLogout}
          mobileNavOpen={mobileNavOpen}
          onToggleMobileNav={() => setMobileNavOpen((prev) => !prev)}
        />

        <main className="admin-content">
          {error && (
            <div className="alert-banner alert-banner--danger" role="alert">
              <div className="alert-icon" aria-hidden="true">!</div>
              <div className="alert-content">
                <p className="alert-title">FAQ Action Failed</p>
                <p className="alert-message">{error}</p>
              </div>
            </div>
          )}

          <div className="faq-admin-grid">
            <section className="admin-panel" aria-labelledby="faq-form-heading">
              <div className="admin-panel-header">
                <h2 id="faq-form-heading" className="admin-panel-title">
                  {editingId ? 'Edit FAQ Entry' : 'Add Approved FAQ Entry'}
                </h2>
              </div>

              <form onSubmit={handleSubmit} className="reg-form">
                {!editingId && (
                  <div className="form-field">
                    <label htmlFor="faq-event" className="field-label">Event</label>
                    <select
                      id="faq-event"
                      className="field-control"
                      value={form.event_id}
                      onChange={(e) => setForm((p) => ({ ...p, event_id: Number(e.target.value) }))}
                    >
                      {events.length > 0 ? (
                        events.map((ev) => (
                          <option key={ev.id} value={ev.id}>{ev.title}</option>
                        ))
                      ) : (
                        <option value={1}>Event #1</option>
                      )}
                    </select>
                  </div>
                )}

                <div className="form-field">
                  <label htmlFor="faq-category" className="field-label">Topic / Category *</label>
                  <input
                    id="faq-category"
                    className="field-control"
                    required
                    maxLength={80}
                    placeholder="e.g., Certificates, Venue, Timing"
                    value={form.category}
                    onChange={(e) => setForm((p) => ({ ...p, category: e.target.value }))}
                  />
                </div>

                <div className="form-field">
                  <label htmlFor="faq-question" className="field-label">Question *</label>
                  <input
                    id="faq-question"
                    className="field-control"
                    required
                    maxLength={500}
                    placeholder="e.g., Will participants receive certificates?"
                    value={form.question}
                    onChange={(e) => setForm((p) => ({ ...p, question: e.target.value }))}
                  />
                </div>

                <div className="form-field">
                  <label htmlFor="faq-answer" className="field-label">Approved Answer *</label>
                  <textarea
                    id="faq-answer"
                    className="field-control field-textarea"
                    required
                    rows={4}
                    maxLength={3000}
                    value={form.answer}
                    onChange={(e) => setForm((p) => ({ ...p, answer: e.target.value }))}
                  />
                </div>

                <div className="form-field">
                  <label htmlFor="faq-keywords" className="field-label">Search Keywords</label>
                  <input
                    id="faq-keywords"
                    className="field-control"
                    maxLength={255}
                    placeholder="comma-separated tags"
                    value={form.keywords}
                    onChange={(e) => setForm((p) => ({ ...p, keywords: e.target.value }))}
                  />
                </div>

                <label className="checkbox-inline">
                  <input
                    type="checkbox"
                    checked={form.is_approved}
                    onChange={(e) => setForm((p) => ({ ...p, is_approved: e.target.checked }))}
                  />
                  <span>Mark as Organizer Approved</span>
                </label>

                <label className="checkbox-inline">
                  <input
                    type="checkbox"
                    checked={form.is_active}
                    onChange={(e) => setForm((p) => ({ ...p, is_active: e.target.checked }))}
                  />
                  <span>Active for Public AI Assistant</span>
                </label>

                <div className="filters-actions">
                  <button type="submit" className="btn btn-primary btn-sm" disabled={saving}>
                    {saving ? 'Saving...' : editingId ? 'Save Changes' : 'Create FAQ'}
                  </button>
                  {editingId && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => {
                        setEditingId(null);
                        setForm(EMPTY_FORM);
                      }}
                    >
                      Cancel Edit
                    </button>
                  )}
                </div>
              </form>
            </section>

            <section aria-labelledby="faq-list-heading">
              <div className="admin-panel-header">
                <h2 id="faq-list-heading" className="admin-panel-title">
                  Existing FAQ Entries ({faqs.length})
                </h2>
              </div>

              {loading ? (
                <div className="admin-state-box" role="status"><p>Loading FAQ entries...</p></div>
              ) : faqs.length === 0 ? (
                <div className="admin-state-box"><p>No FAQ entries created yet.</p></div>
              ) : (
                <div className="faq-list-cards">
                  {faqs.map((faq) => (
                    <article key={faq.id} className="faq-item-card">
                      <div className="faq-item-header">
                        <span className="chat-source-chip">{faq.category}</span>
                        <div className="faq-item-badges">
                          <span className={`status-pill ${faq.is_approved ? 'status-pill--open' : 'status-pill--neutral'}`}>
                            {faq.is_approved ? 'Approved' : 'Unapproved'}
                          </span>
                          <span className={`status-pill ${faq.is_active ? 'status-pill--open' : 'status-pill--closed'}`}>
                            {faq.is_active ? 'Active' : 'Inactive'}
                          </span>
                        </div>
                      </div>
                      <p className="faq-item-question">{faq.question}</p>
                      <p className="faq-item-answer">{faq.answer}</p>
                      <div className="faq-item-actions">
                        <button type="button" className="btn btn-secondary btn-xs" onClick={() => startEdit(faq)}>
                          Edit
                        </button>
                        <button type="button" className="btn btn-secondary btn-xs" onClick={() => toggleFlag(faq, 'is_approved')}>
                          {faq.is_approved ? 'Unapprove' : 'Approve'}
                        </button>
                        <button type="button" className="btn btn-secondary btn-xs" onClick={() => toggleFlag(faq, 'is_active')}>
                          {faq.is_active ? 'Deactivate' : 'Activate'}
                        </button>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </section>
          </div>
        </main>
      </div>
    </div>
  );
}
