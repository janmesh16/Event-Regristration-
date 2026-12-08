import { useCallback, useEffect, useState } from 'react';
import { fetchAttendeeDetail, fetchAttendees } from '../services/adminService';

const INITIAL_FILTERS = {
  search: '',
  eventId: '',
  status: '',
  dateFrom: '',
  dateTo: '',
};

export function useAttendees({ enabled = true, onUnauthorized } = {}) {
  const [filters, setFilters] = useState(INITIAL_FILTERS);
  const [appliedFilters, setAppliedFilters] = useState(INITIAL_FILTERS);
  const [page, setPage] = useState(1);
  const [limit] = useState(20);

  const [items, setItems] = useState([]);
  const [pagination, setPagination] = useState({
    page: 1,
    limit: 20,
    total_items: 0,
    total_pages: 0,
  });
  const [eventOptions, setEventOptions] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const [selectedAttendee, setSelectedAttendee] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState('');
  const [detailOpen, setDetailOpen] = useState(false);

  const loadAttendees = useCallback(async () => {
    if (!enabled) return;
    setLoading(true);
    setError('');

    const res = await fetchAttendees({
      page,
      limit,
      search: appliedFilters.search,
      eventId: appliedFilters.eventId,
      status: appliedFilters.status,
      dateFrom: appliedFilters.dateFrom,
      dateTo: appliedFilters.dateTo,
    });

    if (res.ok && res.data) {
      setItems(res.data.items || []);
      setPagination(
        res.data.pagination || { page, limit, total_items: 0, total_pages: 0 }
      );
      setEventOptions(res.data.event_options || []);
    } else if (res.status === 401 || res.status === 403) {
      onUnauthorized?.();
    } else {
      setError(res.message || 'Unable to load attendees.');
    }

    setLoading(false);
  }, [appliedFilters, enabled, limit, onUnauthorized, page]);

  useEffect(() => {
    loadAttendees();
  }, [loadAttendees]);

  const updateFilterField = useCallback((name, value) => {
    setFilters((prev) => ({ ...prev, [name]: value }));
  }, []);

  const applyFilters = useCallback(
    (overrideFilters) => {
      const next = overrideFilters || filters;
      setPage(1);
      setAppliedFilters(next);
    },
    [filters]
  );

  const resetFilters = useCallback(() => {
    setFilters(INITIAL_FILTERS);
    setAppliedFilters(INITIAL_FILTERS);
    setPage(1);
  }, []);

  const openAttendeeDetail = useCallback(
    async (attendeeId) => {
      setDetailOpen(true);
      setDetailLoading(true);
      setDetailError('');
      setSelectedAttendee(null);

      const res = await fetchAttendeeDetail(attendeeId);
      if (res.ok && res.data) {
        setSelectedAttendee(res.data);
      } else if (res.status === 401 || res.status === 403) {
        setDetailOpen(false);
        onUnauthorized?.();
      } else {
        setDetailError(res.message || 'Unable to load attendee details.');
      }
      setDetailLoading(false);
    },
    [onUnauthorized]
  );

  const closeAttendeeDetail = useCallback(() => {
    setDetailOpen(false);
    setSelectedAttendee(null);
    setDetailError('');
  }, []);

  return {
    filters,
    appliedFilters,
    page,
    items,
    pagination,
    eventOptions,
    loading,
    error,
    selectedAttendee,
    detailOpen,
    detailLoading,
    detailError,
    setPage,
    updateFilterField,
    applyFilters,
    resetFilters,
    reload: loadAttendees,
    openAttendeeDetail,
    closeAttendeeDetail,
  };
}
