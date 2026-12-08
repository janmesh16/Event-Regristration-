import { useCallback, useMemo, useState } from 'react';
import { sendAssistantMessage } from '../services/assistantService';

function createSessionId() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `sess_${crypto.randomUUID().replace(/-/g, '')}`;
  }
  return `sess_${Math.random().toString(36).slice(2, 14)}${Date.now().toString(36)}`;
}

function buildWelcomeMessage(eventTitle) {
  return {
    id: 'welcome',
    role: 'assistant',
    content: `Hello! Ask me about approved details for ${
      eventTitle || 'this event'
    } (such as schedule, venue, registration, certificates, or entry requirements).`,
    answerStatus: 'answered',
    requiresEscalation: false,
    sources: [],
  };
}

export function useAssistantChat({ eventId = 1, eventTitle = '', approvedFaqs = [] }) {
  const [isOpen, setIsOpen] = useState(false);
  const [sessionId, setSessionId] = useState(() => createSessionId());
  const [messages, setMessages] = useState(() => [buildWelcomeMessage(eventTitle)]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  // Only suggest starter questions derived from actual approved & active FAQs
  const starterQuestions = useMemo(
    () =>
      (approvedFaqs || [])
        .filter((faq) => faq && faq.question)
        .slice(0, 4)
        .map((faq) => ({
          id: faq.id,
          question: faq.question,
          category: faq.category,
        })),
    [approvedFaqs]
  );

  const sendQuestion = useCallback(
    async (rawText) => {
      const text = (rawText ?? input).trim();
      if (!text || loading) return;

      const userMsg = {
        id: `u_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
        role: 'user',
        content: text,
      };

      setMessages((prev) => [...prev, userMsg]);
      setInput('');
      setError('');
      setLoading(true);

      const res = await sendAssistantMessage({
        eventId,
        sessionId,
        message: text,
      });

      if (res.ok && res.data) {
        const nextSessionId = res.data.session_id || sessionId;
        if (nextSessionId !== sessionId) {
          setSessionId(nextSessionId);
        }
        setMessages((prev) => [
          ...prev,
          {
            id: `a_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
            role: 'assistant',
            content: res.data.answer,
            answerStatus: res.data.answer_status,
            requiresEscalation: Boolean(res.data.requires_escalation),
            sources: Array.isArray(res.data.sources) ? res.data.sources : [],
          },
        ]);
      } else {
        setError(res.message || 'Unable to get an answer right now.');
      }

      setLoading(false);
    },
    [eventId, input, loading, sessionId]
  );

  const resetConversation = useCallback(() => {
    setSessionId(createSessionId());
    setMessages([buildWelcomeMessage(eventTitle)]);
    setInput('');
    setError('');
  }, [eventTitle]);

  return {
    isOpen,
    setIsOpen,
    messages,
    input,
    setInput,
    loading,
    error,
    starterQuestions,
    sendQuestion,
    resetConversation,
  };
}
