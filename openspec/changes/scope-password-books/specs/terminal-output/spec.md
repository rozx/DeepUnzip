## MODIFIED Requirements

### Requirement: Never print passwords
No output mode SHALL contain a password from the password book or a password entered by the user. A working password SHALL be identified by its 1-based position in the input root's password list (the global book followed by that root's folder book, see `password-books`), as "empty password", or as "entered".

#### Scenario: Archive opened with the fourth password
- **WHEN** an archive opens with the fourth password in the password book
- **THEN** the item line SHALL show `password #4`
- **AND** the password text SHALL NOT appear anywhere in the output
