#pragma once
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>
#include <cerrno>
#include <iostream>
#include <string>

int simulated_accept_fatal_error(int server_fd, sockaddr *address, socklen_t *address_len);
int simulated_accept_abort_conn(int server_fd, sockaddr *address, socklen_t *address_len);
