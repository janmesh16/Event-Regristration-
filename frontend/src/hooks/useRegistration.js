import { useCallback, useEffect, useRef, useState } from 'react';
import { SAMPLE_EVENT_INFO } from '../data/sampleEventInfo';
import { DEMO_SCENARIOS } from '../services/registrationMockAdapter';
import {
  fetchEventInfo,
  isDemoModeDefault,
  submitRegistration,
} from '../services/registrationService';
import { validateField, validateRegistrationForm } from '../utils/validation';

const INITIAL_VALUES = {
  fullName: '',
  email: '',
  organization: '',
  phone: '',
  ticketType: 'GENERAL',
  accommodationNotes: '',
};

const FIELD_ORDER = [
  'fullName',
  'email',
  'organization',
  'phone',
  'ticketType',
  'accommodationNotes',
];

const FIELD_ELEMENT_IDS = {
  fullName: 'reg-full-name',
  email: 'reg-email',
  organization: 'reg-organization',
  phone: 'reg-phone',
  ticketType: 'reg-ticket-general',
  accommodationNotes: 'reg-accommodation-notes',
};

export function useRegistration() {
  const [eventInfo, setEventInfo] = useState(SAMPLE_EVENT_INFO);
  const [approvedFaqs, setApprovedFaqs] = useState([]);
  const [eventLoading, setEventLoading] = useState(true);
  const [isSampleEvent, setIsSampleEvent] = useState(true);

  const [values, setValues] = useState(INITIAL_VALUES);
  const [touched, setTouched] = useState({});
  const [fieldErrors, setFieldErrors] = useState({});
  const [step, setStep] = useState('EDIT'); // 'EDIT' | 'REVIEW'

  const [status, setStatus] = useState('IDLE');
  // 'IDLE' | 'SUBMITTING' | 'SUCCESS' | 'DUPLICATE_REGISTRATION' | 'CAPACITY_FULL' | 'NETWORK_ERROR' | 'VALIDATION_ERROR'
  const [bannerMessage, setBannerMessage] = useState('');
  const [submissionResult, setSubmissionResult] = useState(null);
  const [demoScenario, setDemoScenario] = useState(
    isDemoModeDefault() ? DEMO_SCENARIOS.SUCCESS : DEMO_SCENARIOS.LIVE
  );

  // Synchronous lock to prevent duplicate submissions on rapid repeated clicks
  const isSubmittingRef = useRef(false);

  const loadEvent = useCallback(async (signal) => {
    setEventLoading(true);
    const result = await fetchEventInfo({ signal });
    if (!signal?.aborted) {
      setEventInfo(result.event);
      setApprovedFaqs(result.faqs || []);
      setIsSampleEvent(result.isSample);
      setEventLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadEvent(controller.signal);
    return () => controller.abort();
  }, [loadEvent]);

  const focusFirstError = useCallback((errors) => {
    const firstInvalidField = FIELD_ORDER.find((field) => Boolean(errors[field]));
    if (!firstInvalidField) return;
    const elementId = FIELD_ELEMENT_IDS[firstInvalidField];
    const target = document.getElementById(elementId);
    if (target) {
      target.focus();
      return;
    }
    requestAnimationFrame(() => {
      document.getElementById(elementId)?.focus();
    });
  }, []);

  const handleFieldChange = useCallback(
    (name, value) => {
      setValues((prev) => ({ ...prev, [name]: value }));

      // Non-intrusive UX: clear resolved errors while typing, validate only if already flagged
      setFieldErrors((prev) => {
        if (!prev[name] && !touched[name]) return prev;
        const nextError = validateField(name, value);
        if (!nextError && !prev[name]) return prev;
        const updated = { ...prev };
        if (nextError) {
          updated[name] = nextError;
        } else {
          delete updated[name];
        }
        return updated;
      });

      if (status !== 'IDLE' && status !== 'SUBMITTING' && status !== 'SUCCESS') {
        setStatus('IDLE');
        setBannerMessage('');
      }
    },
    [status, touched]
  );

  const handleFieldBlur = useCallback(
    (name) => {
      setTouched((prev) => ({ ...prev, [name]: true }));
      const error = validateField(name, values[name]);
      setFieldErrors((prev) => {
        const updated = { ...prev };
        if (error) {
          updated[name] = error;
        } else {
          delete updated[name];
        }
        return updated;
      });
    },
    [values]
  );

  const handleReviewSubmit = useCallback(
    (event) => {
      event.preventDefault();
      if (isSubmittingRef.current) return;

      const errors = validateRegistrationForm(values);
      const allTouched = FIELD_ORDER.reduce((acc, key) => ({ ...acc, [key]: true }), {});
      setTouched(allTouched);
      setFieldErrors(errors);

      if (Object.keys(errors).length > 0) {
        setStatus('VALIDATION_ERROR');
        setBannerMessage('Please fix the highlighted fields before continuing.');
        focusFirstError(errors);
        return;
      }

      setStatus('IDLE');
      setBannerMessage('');
      setStep('REVIEW');
    },
    [focusFirstError, values]
  );

  const returnToEdit = useCallback(() => {
    if (isSubmittingRef.current) return;
    setStep('EDIT');
    setStatus('IDLE');
    setBannerMessage('');
  }, []);

  const confirmAndSubmit = useCallback(async () => {
    if (isSubmittingRef.current) return;

    // Re-check client-side validation defensively before sending
    const errors = validateRegistrationForm(values);
    if (Object.keys(errors).length > 0) {
      setStep('EDIT');
      setFieldErrors(errors);
      setStatus('VALIDATION_ERROR');
      setBannerMessage('Please fix the highlighted fields before submitting.');
      focusFirstError(errors);
      return;
    }

    isSubmittingRef.current = true;
    setStatus('SUBMITTING');
    setBannerMessage('');

    try {
      const response = await submitRegistration(values, {
        eventId: eventInfo?.id || 1,
        demoScenario,
      });

      if (response.ok) {
        setSubmissionResult(response);
        setStatus('SUCCESS');
        setBannerMessage('');
        if (!response.isDemo) {
          loadEvent();
        }
        return;
      }

      if (response.state === 'CAPACITY_FULL' || response.state === 'EVENT_UNAVAILABLE') {
        if (!response.isDemo) {
          loadEvent();
        }
      }

      if (response.state === 'VALIDATION_ERROR') {
        const mergedErrors = { ...response.fieldErrors };
        setStep('EDIT');
        setFieldErrors(mergedErrors);
        setStatus('VALIDATION_ERROR');
        setBannerMessage(response.message);
        focusFirstError(mergedErrors);
        return;
      }

      setStatus(response.state || 'NETWORK_ERROR');
      setBannerMessage(response.message || 'Unable to complete registration.');
    } finally {
      isSubmittingRef.current = false;
    }
  }, [demoScenario, eventInfo?.id, focusFirstError, values]);

  const resetRegistration = useCallback(() => {
    isSubmittingRef.current = false;
    setValues(INITIAL_VALUES);
    setTouched({});
    setFieldErrors({});
    setStep('EDIT');
    setStatus('IDLE');
    setBannerMessage('');
    setSubmissionResult(null);
  }, []);

  return {
    eventInfo,
    approvedFaqs,
    eventLoading,
    isSampleEvent,
    values,
    touched,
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
  };
}
