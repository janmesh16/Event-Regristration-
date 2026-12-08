export function ChatAssistant({
  isOpen,
  onToggleOpen,
  messages,
  input,
  onInputChange,
  loading,
  error,
  starterQuestions,
  onSendQuestion,
  onReset,
}) {
  const handleSubmit = (e) => {
    e.preventDefault();
    onSendQuestion();
  };

  // IME-safe Enter-to-submit per Modern Web Guidance
  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (e.nativeEvent?.isComposing || e.keyCode === 229) {
        return;
      }
      onSendQuestion();
    }
  };

  const showStarterChips = messages.length <= 1 && starterQuestions.length > 0;

  return (
    <div className="assistant-dock">
      {!isOpen && (
        <button
          type="button"
          className="assistant-launcher"
          aria-expanded="false"
          aria-controls="faq-assistant-panel"
          onClick={() => onToggleOpen(true)}
        >
          <span className="assistant-launcher-dot" aria-hidden="true" />
          <span>Ask Event FAQ Assistant</span>
        </button>
      )}

      {isOpen && (
        <section
          id="faq-assistant-panel"
          className="assistant-panel"
          aria-label="Event FAQ Assistant"
        >
          <div className="assistant-panel-header">
            <div>
              <p className="assistant-eyebrow">Approved Event Information</p>
              <h2 className="assistant-title">Event FAQ Assistant</h2>
            </div>
            <div className="assistant-header-actions">
              <button
                type="button"
                className="btn btn-secondary btn-xs"
                onClick={onReset}
                disabled={loading}
              >
                New Chat
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-xs"
                aria-label="Close FAQ assistant"
                onClick={() => onToggleOpen(false)}
              >
                Close
              </button>
            </div>
          </div>

          <div className="assistant-messages" role="log" aria-live="polite">
            {messages.map((msg) => (
              <article
                key={msg.id}
                className={`chat-bubble chat-bubble--${msg.role}`}
              >
                <p className="chat-role-label">
                  {msg.role === 'user' ? 'You' : 'Event Assistant'}
                </p>
                <p className="chat-text">{msg.content}</p>

                {msg.role === 'assistant' && msg.requiresEscalation && (
                  <p className="chat-escalation-tag">
                    Unanswered by approved FAQs &mdash; Coordinator clarification needed
                  </p>
                )}

                {msg.role === 'assistant' && msg.sources?.length > 0 && (
                  <div className="chat-sources" aria-label="FAQ sources">
                    {msg.sources.map((src) => (
                      <span key={src.faq_id} className="chat-source-chip">
                        Source: {src.topic}
                      </span>
                    ))}
                  </div>
                )}
              </article>
            ))}

            {loading && (
              <div className="chat-loading" role="status">
                <span className="chat-spinner" aria-hidden="true" />
                <span>Searching approved event FAQs...</span>
              </div>
            )}
          </div>

          {showStarterChips && (
            <div className="starter-questions" aria-label="Suggested questions">
              <p className="starter-label">Suggested questions:</p>
              <div className="starter-grid">
                {starterQuestions.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className="starter-chip"
                    onClick={() => onSendQuestion(item.question)}
                    disabled={loading}
                  >
                    {item.question}
                  </button>
                ))}
              </div>
            </div>
          )}

          {error && (
            <div className="assistant-error" role="alert">
              <p>{error}</p>
            </div>
          )}

          <form onSubmit={handleSubmit} className="assistant-input-form">
            <label htmlFor="assistant-message-input" className="visually-hidden">
              Ask a question about the event
            </label>
            <textarea
              id="assistant-message-input"
              name="message"
              className="assistant-textarea"
              rows={2}
              maxLength={1000}
              placeholder="Ask about date, venue, certificates, or entry..."
              value={input}
              onChange={(e) => onInputChange(e.target.value)}
              onKeyDown={handleKeyDown}
              disabled={loading}
            />
            <button
              type="submit"
              className="btn btn-primary btn-sm"
              disabled={loading || !input.trim()}
            >
              Send
            </button>
          </form>
        </section>
      )}
    </div>
  );
}
