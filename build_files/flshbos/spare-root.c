/* The one set-user-ID program of the spare piece: a fixed list of commands, a clean environment, nothing of the
 * caller's choice but the arguments to them. SPDX-License-Identifier: Apache-2.0 */
#define _GNU_SOURCE
#include <fcntl.h>
#include <grp.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>

int main(int argc, char **argv)
{
	static const char *const verbs[] = {"unstick", "back", "rootshell", "reboot", "poweroff"};
	static const int reset[] = {SIGHUP, SIGINT, SIGQUIT, SIGPIPE, SIGTERM, SIGCHLD, SIGXFSZ, SIGTSTP, SIGTTIN, SIGTTOU};
	struct rlimit big = {RLIM_INFINITY, RLIM_INFINITY}, files = {1024, 4096};
	char caller[16], *args[24] = {"/usr/bin/python3", "-I", "/usr/lib/flshbos/spare.py", caller};
	const char *term = getenv("TERM");
	char *env[] = {"PATH=/usr/bin", "LC_ALL=C.UTF-8",
	               term && !strcmp(term, "vt100") ? "TERM=vt100" : "TERM=linux", NULL};
	sigset_t none;
	size_t i, n = 4;
	int known = 0, fd;

	for (i = 0; argc > 1 && i < sizeof verbs / sizeof *verbs; i++)
		known |= !strcmp(argv[1], verbs[i]);
	if (!known || argc > 16) {
		fputs("type help.\n", stderr);
		return 2;
	}
	for (fd = 0; fd < 3; fd++)
		if (fcntl(fd, F_GETFD) < 0 && open("/dev/null", O_RDWR) != fd)
			return 1;
	snprintf(caller, sizeof caller, "%u", (unsigned)getuid());
	for (i = 1; i < (size_t)argc; i++)
		args[n++] = argv[i];
	args[n] = NULL;
	for (i = 0; i < sizeof reset / sizeof *reset; i++)
		signal(reset[i], SIG_DFL);
	sigemptyset(&none);
	sigprocmask(SIG_SETMASK, &none, NULL);
	setrlimit(RLIMIT_FSIZE, &big);
	setrlimit(RLIMIT_NOFILE, &files);
	umask(022);
	if (setgroups(0, NULL) || setresgid(0, 0, 0) || setresuid(0, 0, 0) || chdir("/")) {
		fputs("spare-root: not allowed\n", stderr);
		return 1;
	}
	execve(args[0], args, env);
	perror("spare-root");
	return 1;
}
