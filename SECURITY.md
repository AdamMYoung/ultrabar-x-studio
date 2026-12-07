# Security policy

Report vulnerabilities privately through GitHub's "Report a vulnerability" (Security tab), not
public issues. Studio stores tokens in the OS keychain and can run actions on your computer and
send commands to your Core; treat plugins as trusted code. A third-party plugin is not started
until you accept its permissions, but its module is imported before that and it is not sandboxed.
