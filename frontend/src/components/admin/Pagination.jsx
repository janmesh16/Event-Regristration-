export function Pagination({ page, limit, totalItems, totalPages, loading, onPageChange }) {
  if (totalItems === 0 || totalPages === 0) {
    return null;
  }

  const startItem = (page - 1) * limit + 1;
  const endItem = Math.min(page * limit, totalItems);

  const pageNumbers = [];
  const startPage = Math.max(1, page - 2);
  const endPage = Math.min(totalPages, page + 2);
  for (let p = startPage; p <= endPage; p += 1) {
    pageNumbers.push(p);
  }

  return (
    <nav className="pagination-bar" aria-label="Attendee list pagination">
      <p className="pagination-summary">
        Showing {startItem}–{endItem} of {totalItems} attendees
      </p>

      <div className="pagination-controls">
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          disabled={loading || page <= 1}
          onClick={() => onPageChange(page - 1)}
        >
          Previous
        </button>

        {pageNumbers.map((num) => (
          <button
            key={num}
            type="button"
            className={`btn btn-sm ${num === page ? 'btn-primary' : 'btn-secondary'}`}
            aria-current={num === page ? 'page' : undefined}
            disabled={loading}
            onClick={() => onPageChange(num)}
          >
            {num}
          </button>
        ))}

        <button
          type="button"
          className="btn btn-secondary btn-sm"
          disabled={loading || page >= totalPages}
          onClick={() => onPageChange(page + 1)}
        >
          Next
        </button>
      </div>
    </nav>
  );
}
