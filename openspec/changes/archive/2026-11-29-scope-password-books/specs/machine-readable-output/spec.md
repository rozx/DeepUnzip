## MODIFIED Requirements

### Requirement: Never include passwords in JSON
JSON events SHALL identify a password only as `password_index` (its 1-based position in the input root's password list, which is the global book followed by that root's folder book, see `password-books`; `0` for the empty password), as `"entered"` for a user-entered password, or as `null` when no password was needed.

#### Scenario: Item opened with a password
- **WHEN** an archive opens with the fourth password
- **THEN** its `item` event SHALL contain `"password_index": 4`
- **AND** the password text SHALL NOT appear in any event
