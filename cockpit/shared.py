"""What the database has just added up, shared between dashboards for the length of one refresh.

The key is the finished query. Frappe has written the reader's permissions into it, so two readers share a result only
when they ask for the same records."""

from hashlib import sha256
from time import time

import frappe

SHORTEST = 30  # seconds between two refreshes


def refresh_every() -> int:
	return max(frappe.get_cached_doc("Cockpit Settings").refresh_every or 60, SHORTEST)


class Shared:
	def __init__(self, fresh=False):
		self.fresh = fresh  # do not take what is there, but leave the new result for the others
		self.oldest = time()
		self.broken = False

	@property
	def age(self) -> int:
		"""Seconds since the oldest result was read from the database."""
		return max(round(time() - self.oldest), 0)

	def read(self, key, ask, share=True) -> list:
		"""The rows of `ask()`, or those that the same `key` gave a moment ago.

		`key`: the query, its parameters and whatever else shapes the rows."""
		# after a write this transaction sees rows that the others do not
		if not share or frappe.db.transaction_writes:
			return ask()
		key = f"cockpit_rows:{sha256(repr(key).encode()).hexdigest()}"
		found = None if self.fresh else self._try(lambda: frappe.cache.get_value(key, expires=True))
		if not found:
			found = time(), ask()
			self._try(lambda: frappe.cache.set_value(key, found, expires_in_sec=refresh_every()))
		at, rows = found
		self.oldest = min(self.oldest, at)
		# copies: Frappe keeps the very object for the rest of the request, and the rows are converted in place
		return [frappe._dict(row) for row in rows]

	def _try(self, use):
		"""Without the cache the figures come from the database. After a timeout it is not tried again in this request."""
		if self.broken:
			return None
		try:
			return use()
		except Exception:
			self.broken = True
			return None
