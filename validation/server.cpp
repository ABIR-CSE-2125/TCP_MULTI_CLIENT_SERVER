#include "communication.hpp"
#include "config.hpp"
#include "thread_pool.hpp"
#include "unique_socket.hpp"
#include "logger.hpp"
#include "client_connection.hpp"
#include "scenario/test_scenario.hpp"
#include "operation/simulated_accept.hpp"
#include "composition/validation_dependencies.hpp"
#include "validation/queue/validation_client_queue.hpp"

#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>
#include <csignal>
#include <cerrno>
#include <iostream>
#include <optional>
#include <string>
#include <utility>

constexpr const char *OWNER = "SERVER";
volatile std::sig_atomic_t shutdown_requested = 0;

void handle_shutdown_signal(int)
{
    shutdown_requested = 1;
}

int main(int argc, char *argv[])
{
    ServerConfig config;
    if (!load_config("config/server.conf", config))
    {
        std::cerr << "Failed to load server configuration. Exiting.\n";
        return 1;
    }
    // Instantiate Logger
    Logger logger(config.log_level);

    int exit_status = 0;
    auto scenario = parse_test_scenario(argc, argv, logger);
    if (!scenario)
    {
        std::cerr << "Invalid validation argument.\n";
        return 1;
    }

    ValidationDependencies dependencies = create_validation_dependencies(*scenario);

    // Load Config
    // Instantiate a new Socket Connection
    int socket_fd = create_socket(logger, OWNER, &socket);
    if (socket_fd < 0)
        return 1;
    // BIND SOCKET
    if (!bind_socket(socket_fd, config.server_ip, config.server_port, logger, OWNER, &bind))
    {
        close(socket_fd);
        return 1;
    }
    // START LISTENING
    if (!start_listening(socket_fd, config.listen_backlog, logger, OWNER, &listen))
    {
        close(socket_fd);
        return 1;
    }
    // Create Signal Handler
    struct sigaction sa{};
    sa.sa_handler = handle_shutdown_signal;
    sigemptyset(&sa.sa_mask);
    sa.sa_flags = 0;
    // Registe Signals to Signal Handler
    sigaction(SIGINT, &sa, nullptr);
    sigaction(SIGTERM, &sa, nullptr);
    // Create The Thread pool
    ThreadPool thread_pool(config.num_thread, config, logger, *dependencies.client_queue, *dependencies.fault_hook);
    // Start accpeting and handling Clients
    bool server_running = true;

    while (!shutdown_requested && server_running)
    {
        sockaddr_in client_address{};

        AcceptResult result = accept_client(
            socket_fd, client_address, logger, OWNER, dependencies.accept_operation);

        switch (result.status)
        {
        case AcceptStatus::INTERRUPTED:
            if (shutdown_requested)
                server_running = false;
            break;

        case AcceptStatus::TRANSIENT_ERROR:
            continue;

        case AcceptStatus::FATAL_ERROR:
            server_running = false;
            exit_status = 1;
            break;

        case AcceptStatus::SUCCESS:
        {
            UniqueSocket client_socket(result.client_socket_fd);
            ClientConnection client_conn{
                generate_connection_id(),
                std::move(client_socket)};
            std::string connection_context = "ID=" + client_conn.id + " | FD=" + std::to_string(client_conn.socket.get());
            logger.log(
                LogLevel::INFO, OWNER,
                "Client : ID=" + client_conn.id +
                    " | FD=" + std::to_string(client_conn.socket.get()) +
                    " | State=ACCEPTED");
            try
            {
                if (!thread_pool.enqueue_client(std::move(client_conn)))
                {
                    logger.log(
                        LogLevel::WARN,
                        OWNER,
                        connection_context + " | State=REJECTED");
                }
            }
            catch (const std::exception &e)
            {
                logger.log(
                    LogLevel::ERROR,
                    OWNER,
                    connection_context +
                        " | State=FAILED | Reason: " + std::string(e.what()));
            }
            catch (...)
            {
                logger.log(
                    LogLevel::ERROR,
                    OWNER,
                    connection_context +
                        " | State=FAILED | Reason: Unknown error");
            }
            break;
        }
        }
    }
    // thread_pool.shutdown();
    close(socket_fd);
    return exit_status;
}
