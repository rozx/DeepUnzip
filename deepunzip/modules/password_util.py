from deepunzip.classes.PasswordBook import PasswordBooks


def open_books() -> PasswordBooks:
    """Open the password books of this program 打开本程序的密码本

    The global book is loaded now; a folder book is loaded when the view of
    its input root is first asked for (`PasswordBooks.for_root`).
    """
    return PasswordBooks()
