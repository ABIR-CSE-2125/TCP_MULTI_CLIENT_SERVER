#include "simulated_accept.hpp"


int simulated_accept_fatal_error(int server_fd, sockaddr *address, socklen_t *address_len)
{
    static bool error_injected = false;

    if (!error_injected)
    {
        error_injected = true;
        errno = EBADF;
        return -1;
    }

    return ::accept(server_fd, address, address_len);
}

int simulated_accept_abort_conn(int server_fd, sockaddr *address, socklen_t *address_len)
{
    static bool error_injected = false;

    if (!error_injected)
    {
        error_injected = true;
        errno = ECONNABORTED;
        return -1;
    }

    return ::accept(server_fd, address, address_len);
}
