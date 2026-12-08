import { useEffect } from 'react';
import { ChatAssistant } from '../components/assistant/ChatAssistant';
import { EventInfo } from '../components/EventInfo';
import { Header } from '../components/Header';
import { RegistrationForm } from '../components/RegistrationForm';
import { RegistrationSuccess } from '../components/RegistrationSuccess';
import { useAssistantChat } from '../hooks/useAssistantChat';
import { useRegistration } from '../hooks/useRegistration';
import { DEMO_SCENARIOS } from '../services/registrationMockAdapter';

export function RegistrationPage({ onNavigate }) {
  const {
    eventInfo,
    approvedFaqs,
    eventLoading,
    isSampleEvent,
    values,
    fieldErrors,
    step,
    status,
    bannerMessage,
    submissionResult,
    demoScenario,
    setDemoScenario,
    handleFieldChange,
    handleFieldBlur,
    handleReviewSubmit,
    returnToEdit,
    confirmAndSubmit,
    resetRegistration,
  } = useRegistration();

  const isDemoMode = demoScenario !== DEMO_SCENARIOS.LIVE;

  const assistant = useAssistantChat({
    eventId: eventInfo?.id || 1,
    eventTitle: eventInfo?.title || '',
    approvedFaqs,
  });

  useEffect(() => {
    if (status === 'SUCCESS') {
      document.title = submissionResult?.isDemo
        ? 'Demo Preview | Event Registration'
        : 'Registration Confirmed | Event Registration';
    } else if (step === 'REVIEW') {
      document.title = 'Review Details | Event Registration';
    } else {
      document.title = `${eventInfo?.title || 'Event Registration'} | Registration`;
    }
  }, [eventInfo?.title, status, step, submissionResult?.isDemo]);

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link visually-hidden">
        Skip to main content
      </a>

      <Header
        demoScenario={demoScenario}
        onDemoScenarioChange={setDemoScenario}
        onNavigate={onNavigate}
      />

      <main id="main-content" className="container main-layout" tabIndex={-1}>
        <aside className="event-column" aria-label="Event summary">
          <EventInfo event={eventInfo} loading={eventLoading} isSample={isSampleEvent} />

          <div className="assistant-inline-card">
            <div>
              <p className="assistant-inline-title">Questions about this event?</p>
              <p className="assistant-inline-sub">
                Get answers grounded in organizer-approved FAQs.
              </p>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => assistant.setIsOpen(true)}
            >
              Open FAQ Assistant
            </button>
          </div>
        </aside>

        <div className="form-column">
          {status === 'SUCCESS' && submissionResult ? (
            <RegistrationSuccess result={submissionResult} onRegisterAnother={resetRegistration} />
          ) : (
            <RegistrationForm
              values={values}
              fieldErrors={fieldErrors}
              step={step}
              status={status}
              bannerMessage={bannerMessage}
              isDemoMode={isDemoMode}
              onFieldChange={handleFieldChange}
              onFieldBlur={handleFieldBlur}
              onReviewSubmit={handleReviewSubmit}
              onReturnToEdit={returnToEdit}
              onConfirmSubmit={confirmAndSubmit}
            />
          )}
        </div>
      </main>

      <footer className="site-footer">
        <div className="container footer-inner">
          <p>
            AI-Powered Event Registration Assistant &middot; Case Study No. 167 (Phase 2 Attendee
            Interface)
          </p>
          <p>Attendee records are kept private and are accessible only to authorized coordinators.</p>
        </div>
      </footer>

      <ChatAssistant
        isOpen={assistant.isOpen}
        onToggleOpen={assistant.setIsOpen}
        messages={assistant.messages}
        input={assistant.input}
        onInputChange={assistant.setInput}
        loading={assistant.loading}
        error={assistant.error}
        starterQuestions={assistant.starterQuestions}
        onSendQuestion={assistant.sendQuestion}
        onReset={assistant.resetConversation}
      />
    </div>
  );
}
