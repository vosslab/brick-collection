"""Shared Textual TUI base class for task-runner scripts."""

import sys
import time
import asyncio
import argparse

import libbrick.common

try:
	# PIP3 modules
	from rich.text import Text
	from textual.app import App, ComposeResult
	from textual.containers import Horizontal, Vertical
	from textual.widgets import DataTable, RichLog, Static
	TEXTUAL_AVAILABLE = True
except ImportError:
	TEXTUAL_AVAILABLE = False


#============================================
def add_tui_args(parser: argparse.ArgumentParser) -> None:
	"""
	Add --tui/--cli mutually exclusive group to an argparse parser.

	Args:
		parser (argparse.ArgumentParser): The parser to add TUI flags to.
	"""
	tui_group = parser.add_mutually_exclusive_group()
	tui_group.add_argument(
		'-T', '--tui', dest='use_tui', action='store_true',
		help='use Textual TUI interface',
	)
	tui_group.add_argument(
		'-C', '--cli', dest='use_tui', action='store_false',
		help='use plain CLI output',
	)
	parser.set_defaults(use_tui=True)


#============================================
def should_use_tui(args: argparse.Namespace) -> bool:
	"""
	Decide whether to use the Textual TUI.

	Args:
		args (argparse.Namespace): Parsed arguments with use_tui attribute.

	Returns:
		bool: True if the TUI should be used.
	"""
	is_available = TEXTUAL_AVAILABLE and args.use_tui and sys.stdout.isatty()
	return is_available


#============================================
def compute_column_widths(col_order: list, col_modes: dict,
		content_widths: dict, avail: int, pad: int) -> dict:
	"""
	Compute a width for every column given the available table width.

	Width modes (per column key in col_modes):
		int            fixed width
		None           auto: widest content seen so far
		("flex",lo,hi) auto content clamped to the [lo, hi] range
		"fill"         take all remaining width (at most one column)

	Fixed, auto, and flex columns are sized first; a single "fill" column
	absorbs whatever width is left so a trailing column does not stretch.

	Args:
		col_order (list): Column keys in display order.
		col_modes (dict): Maps column key to its width mode.
		content_widths (dict): Maps column key to its widest content width.
		avail (int): Total content width available to the table.
		pad (int): Horizontal padding Textual adds per column.

	Returns:
		dict: Maps column key to an integer width (at least 1).
	"""
	widths = {}
	fill_key = None
	# Width consumed by all non-fill columns, including per-column padding.
	used = 0
	for key in col_order:
		mode = col_modes[key]
		if mode == "fill":
			# The fill column still costs padding; its width is the remainder.
			fill_key = key
			used += pad
			continue
		content = content_widths.get(key, 1)
		if isinstance(mode, int):
			width = mode
		elif isinstance(mode, tuple):
			# Flex: clamp the measured content width to [lo, hi].
			width = max(mode[1], min(mode[2], content))
		else:
			# Auto: size to content.
			width = content
		width = max(1, width)
		widths[key] = width
		used += width + pad
	if fill_key is not None:
		# Leftover width goes to the fill column, with a small floor.
		widths[fill_key] = max(10, avail - used)
	return widths


if TEXTUAL_AVAILABLE:
	#============================================
	class TaskRunnerApp(App):
		"""
		Base Textual TUI app for running a list of tasks with progress tracking.

		Subclasses must implement:
			get_columns() -> list of (key, label) tuples
			get_row_label(task) -> str
			process_task(task) -> tuple of (ok: bool, summary: str)
		"""

		STATUS_STYLES = {
			"pending": "yellow",
			"running": "cyan",
			"ok": "green",
			"failed": "red",
		}

		CSS = (
			"#root { height: 1fr; }\n"
			"#top_row { height: 40%; min-height: 10; }\n"
			"#metrics_box { width: 30%; height: 1fr; border: solid gray; }\n"
			"#metrics_title { height: 1; }\n"
			"#metrics { height: 1fr; }\n"
			"#footer_note { height: 1; }\n"
			"#messages { width: 70%; height: 1fr; border: solid gray; }\n"
			"#task_table { height: 1fr; border: solid gray; }\n"
		)

		def __init__(self, tasks: list, title: str = "Task Runner") -> None:
			super().__init__()
			self.tasks = tasks
			self.app_title = title
			self.total = len(tasks)
			self.start_time = time.time()
			self.completed = 0
			self.failed = 0
			self.durations = []
			self.log_lines = []
			self.task_rows = []
			self.column_keys = {}
			# Column layout bookkeeping, populated in compose():
			#   _col_order: column keys in display order
			#   _col_modes: key -> width mode (int fixed, None auto-content,
			#               ("flex", lo, hi) content clamped, "fill" remainder)
			#   _content_widths: key -> widest plain-text cell seen so far
			self._col_order = []
			self._col_modes = {}
			self._content_widths = {}

		def format_status(self, status: str) -> Text:
			"""Format a status string with color styling."""
			style = self.STATUS_STYLES.get(status, "")
			if style:
				return Text(status, style=style)
			return Text(status)

		def get_columns(self) -> list:
			"""
			Return column definitions as a list of tuples.

			Each tuple is (key, label) or (key, label, width) where width
			is an optional integer to set a fixed column width.

			Must be implemented by subclasses.
			"""
			raise NotImplementedError

		def get_row_label(self, task) -> str:
			"""
			Return a display label for a task row.

			Must be implemented by subclasses.
			"""
			raise NotImplementedError

		def process_task(self, task) -> tuple:
			"""
			Process a single task. Runs in a background thread.

			Must be implemented by subclasses.

			IMPORTANT: Do NOT access Textual widgets from this method.
			Widget updates must be done through the returned column_updates dict.

			Returns:
				tuple: (ok: bool, summary: str, column_updates: dict)
				column_updates maps column key to display value, applied
				to the task table after the thread completes.
			"""
			raise NotImplementedError

		def compose(self) -> ComposeResult:
			"""Build the TUI layout."""
			with Vertical(id="root"):
				with Horizontal(id="top_row"):
					with Vertical(id="metrics_box"):
						yield Static(self.app_title, id="metrics_title")
						yield Static("Ready", id="metrics")
						yield Static("Press q to quit", id="footer_note")
					yield RichLog(id="messages", wrap=True, highlight=False)
				table = DataTable(id="task_table", zebra_stripes=True)
				table.cursor_type = "row"
				self.task_rows = []
				columns = self.get_columns()
				# Index column: fixed width sized to the largest row number.
				index_width = max(len(str(self.total)), 1)
				self._register_column(table, "index", "#", index_width)
				# Custom columns from the subclass. The optional third tuple
				# element is a width mode (see _relayout_columns for the spec).
				for col_def in columns:
					key = col_def[0]
					col_label = col_def[1]
					col_mode = col_def[2] if len(col_def) > 2 else None
					self._register_column(table, key, col_label, col_mode)
				# Status and sec are always-present trailing columns. Both are
				# narrow and fixed so they never steal width from the data.
				self._register_column(table, "status", "status", 8)
				self._register_column(table, "sec", "sec", 5)
				# Populate rows from tasks
				for idx, task in enumerate(self.tasks, start=1):
					label = self.get_row_label(task)
					# Truncate long labels
					if len(label) > 120:
						label = label[:117] + "..."
					# Build the row values: index, custom columns (empty), status, sec
					row_values = [str(idx)]
					row_values.extend([""] * len(columns))
					row_values.append(self.format_status("pending"))
					row_values.append("")
					row_key = table.add_row(*row_values)
					self.task_rows.append(row_key)
				yield table

		def _register_column(self, table, key: str, label: str, mode) -> None:
			"""
			Add a column and record its width mode and starting content width.

			Args:
				table (DataTable): The table to add the column to.
				key (str): Column key used in column_keys and updates.
				label (str): Header label.
				mode: Width mode. See _relayout_columns for the spec.
			"""
			self.column_keys[key] = table.add_column(label)
			self._col_order.append(key)
			self._col_modes[key] = mode
			# Seed content width from the header so a column is never
			# narrower than its own label.
			self._content_widths[key] = len(label)

		def _relayout_columns(self) -> None:
			"""
			Recompute and apply column widths to fit the current table width.

			Width modes (the third element of a get_columns() tuple):
				int           fixed width
				None          auto: widest content seen so far
				("flex",lo,hi) auto, clamped to the [lo, hi] range
				"fill"        take all remaining width (one column only)

			Fixed and narrow columns are sized first; the single "fill"
			column absorbs the leftover width so the trailing "sec" column
			no longer stretches.
			"""
			tables = self.query(DataTable)
			if not tables:
				return
			table = tables.first()
			avail = table.scrollable_content_region.width
			if avail <= 0:
				return
			# Per-column horizontal padding Textual adds around cell content.
			pad = getattr(table, "cell_padding", 1) * 2
			widths = compute_column_widths(
				self._col_order, self._col_modes, self._content_widths,
				avail, pad,
			)
			for key, width in widths.items():
				column = table.columns[self.column_keys[key]]
				column.auto_width = False
				column.width = width
			table.refresh(layout=True)

		def on_resize(self, event) -> None:
			"""Re-fit column widths when the terminal size changes."""
			self._relayout_columns()

		def on_mount(self) -> None:
			"""Start running tasks when the app is mounted."""
			# Fit columns once the table has a real size, then run tasks.
			self.call_after_refresh(self._relayout_columns)
			self.run_worker(self.run_tasks, exclusive=True)

		def append_log(self, message: str) -> None:
			"""Append a message to the log panel with a 200-line cap."""
			self.log_lines.append(message)
			if len(self.log_lines) > 200:
				self.log_lines = self.log_lines[-200:]
			log_widget = self.query_one(RichLog)
			log_widget.write(message)

		def get_extra_metrics(self) -> str:
			"""
			Return extra metrics text appended to the panel.

			Subclasses may override to inject script-specific lines
			(e.g., a running dollar total). Default is empty.
			"""
			return ""

		def update_metrics(self) -> None:
			"""Update the metrics panel with progress, elapsed, and ETA."""
			elapsed = time.time() - self.start_time
			# Exclude cached lookups (< 1s) from ETA averaging so that fast
			# cache hits do not skew the estimate for slow API-bound tasks.
			slow = [d for d in self.durations if d >= 1.0]
			if slow:
				avg = sum(slow) / len(slow)
				eta = avg * (self.total - self.completed)
				avg_text = f"{avg:.1f}s"
			elif self.completed > 0:
				# Only cached tasks seen so far; we cannot estimate API cost
				avg = sum(self.durations) / self.completed
				eta = 0.0
				avg_text = f"{avg:.1f}s (cached)"
			else:
				eta = 0.0
				avg_text = "--"
			metrics = (
				f"Completed: {self.completed}/{self.total}\n"
				f"Elapsed: {libbrick.common.format_duration(elapsed)}\n"
				f"ETA: {libbrick.common.format_duration(eta)}\n"
				f"Sec/part: {avg_text}"
			)
			extra = self.get_extra_metrics()
			if extra:
				metrics += "\n" + extra
			self.query_one("#metrics", Static).update(metrics)

		def update_row_column(self, idx: int, column_key: str, value) -> None:
			"""Update a specific cell in the task table."""
			table = self.query_one(DataTable)
			row_key = self.task_rows[idx]
			table.update_cell(row_key, self.column_keys[column_key], value)
			# Track the widest plain-text value so content-driven columns can
			# re-fit. Values may be Rich Text (status) or plain strings.
			plain = value.plain if hasattr(value, "plain") else str(value)
			if len(plain) > self._content_widths.get(column_key, 0):
				self._content_widths[column_key] = len(plain)
				# Only auto (None) and flex (tuple) columns size to content;
				# fixed and fill columns do not move when content grows.
				mode = self._col_modes.get(column_key)
				if mode is None or isinstance(mode, tuple):
					self._relayout_columns()

		async def run_tasks(self) -> None:
			"""Iterate through tasks, running each and updating the UI."""
			table = self.query_one(DataTable)
			for idx, task in enumerate(self.tasks):
				# Mark row as running and scroll table to current task
				self.update_row_column(idx, "status", self.format_status("running"))
				table.move_cursor(row=idx)
				start = time.time()
				# Run process_task in a background thread via asyncio
				ok, summary, column_updates = await asyncio.to_thread(
					self.process_task, task
				)
				duration = time.time() - start
				self.durations.append(duration)
				self.completed += 1
				# Apply column updates returned by process_task
				if column_updates:
					for col_key, col_value in column_updates.items():
						self.update_row_column(idx, col_key, col_value)
				# Update row status and time
				status = "ok" if ok else "failed"
				if not ok:
					self.failed += 1
				self.update_row_column(idx, "status", self.format_status(status))
				self.update_row_column(idx, "sec", f"{duration:.1f}")
				# Log the result
				label = self.get_row_label(task)
				if len(label) > 44:
					label = label[:41] + "..."
				self.append_log(f"{status.upper()} {label} ({duration:.1f}s)")
				if summary:
					self.append_log(summary[:2000])
				self.update_metrics()
				# Re-fit columns after each part so the layout settles as
				# real data fills in (and tracks any terminal resize).
				self._relayout_columns()
			self.append_log("All tasks completed.")
			self.mark_finished()

		def mark_finished(self) -> None:
			"""Highlight the metrics panel when all tasks are done."""
			# Green border + banner on success, red on any failure
			if self.failed > 0:
				color = "red"
				banner = f"FAILED ({self.failed}/{self.total} errors)"
			else:
				color = "green"
				banner = "DONE"
			metrics_box = self.query_one("#metrics_box")
			metrics_box.styles.border = ("heavy", color)
			footer = self.query_one("#footer_note", Static)
			footer.update(Text(f"{banner} - press q to quit", style=f"bold {color}"))
			title_widget = self.query_one("#metrics_title", Static)
			title_widget.update(
				Text(f"{banner}: {self.app_title}", style=f"bold {color}")
			)

		def on_key(self, event) -> None:
			"""Handle key presses."""
			if event.key == "q":
				self.exit()
